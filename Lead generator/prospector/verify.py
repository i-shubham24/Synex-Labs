"""
Checks every lead against Google Maps (Places API) before it can be contacted.

OpenStreetMap listings are often years old: numbers change hands and businesses close. A lead
is shown in "To contact" and sent to Telegram only after Google confirms the business is open,
and its phone, website, rating and Maps link are replaced with what Google shows today.
Leads that are closed, or that Google cannot find, are set aside with the reason.
"""

import difflib
import json
import logging
import re
from collections import Counter
from datetime import timedelta
from typing import Any, Dict, List, Optional

import requests

from config.settings import settings
from database.db import get_connection
from database.prospect_repository import ProspectRepository, _fmt, _now, _now_dt
from .sources import Business, GooglePlacesSource, PLACES_API

logger = logging.getLogger("prospector.verify")

NO_SITE_TIERS = ("no_website", "no_website_unverified", "social_only")
CITY_ALIASES = [
    {"bengaluru", "bangalore"}, {"mumbai", "bombay"}, {"delhi", "new delhi"},
    {"gurugram", "gurgaon"}, {"chennai", "madras"}, {"kolkata", "calcutta"}, {"zurich", "zürich"},
]
NAME_NOISE = re.compile(r"\[[^\]]*\]|\([^)]*\)|\b(pvt|private|ltd|limited|llp|the|and|&)\b", re.I)


def _norm_name(name: str) -> str:
    text = NAME_NOISE.sub(" ", (name or "").lower())
    return " ".join(re.sub(r"[^a-z0-9ऀ-ॿ ]+", " ", text).split())


def _city_words(city: str) -> set:
    first = (city or "").split(",")[0].strip().lower()
    for group in CITY_ALIASES:
        if first in group:
            return group
    return {first} if first else set()


def _last8(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")[-8:]


def match_score(p: Dict[str, Any], place: Dict[str, Any]) -> float:
    """0..1: how sure we are that this Google place is the lead. 0 means a different business."""
    g_name = (place.get("displayName") or {}).get("text", "")
    address = (place.get("formattedAddress") or "").lower()
    cities = _city_words(p.get("city") or "")
    if cities and not any(c in address for c in cities):
        return 0.0
    a, b = _norm_name(p.get("name") or ""), _norm_name(g_name)
    if not a or not b:
        return 0.0
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    if len(a) >= 5 and len(b) >= 5 and (a in b or b in a):
        ratio = max(ratio, 0.9)
    lead_phones = {_last8(x) for x in re.split(r"[;,/]", p.get("phone") or "") if len(_last8(x)) == 8}
    g_phone = _last8(place.get("internationalPhoneNumber") or place.get("nationalPhoneNumber") or "")
    if g_phone and g_phone in lead_phones and ratio >= 0.5:
        ratio = max(ratio, 0.95)  # same number and a similar name
    return ratio


def lookup(p: Dict[str, Any], api_key: str) -> Optional[Dict[str, Any]]:
    """The Google place for this lead, or None when no listing matches. Raises on API errors."""
    where = p.get("address") or p.get("city") or ""
    body = {"textQuery": f"{p['name']}, {where}", "pageSize": 5, "includeFutureOpeningBusinesses": True}
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": GooglePlacesSource.FIELD_MASK.replace(",nextPageToken", ""),
    }
    resp = requests.post(GooglePlacesSource.ENDPOINT, json=body, headers=headers, timeout=30.0)
    ProspectRepository.add_calls(PLACES_API, 1)
    if not resp.ok:
        try:
            message = resp.json().get("error", {}).get("message", resp.text[:200])
        except ValueError:
            message = resp.text[:200]
        raise RuntimeError(f"Places API {resp.status_code}: {message}")
    best, best_score = None, 0.0
    for place in resp.json().get("places", []):
        score = match_score(p, place)
        if score > best_score:
            best, best_score = place, score
    return best if best_score >= 0.72 else None


def _set_aside(pid: int, verdict: str, note: str):
    with get_connection() as conn:
        conn.execute(
            """UPDATE prospects SET status = 'ignored', priority = 0, verify_status = ?, verify_note = ?,
               verified_at = ? WHERE id = ? AND status IN ('new','alerted');""",
            (verdict, note, _now(), pid),
        )
        conn.commit()


def _emails_on_site(p: Dict[str, Any], audit: Optional[Dict[str, Any]]) -> List[str]:
    if audit is None:
        try:
            audit = json.loads(p.get("audit_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            audit = {}
    return [e.lower() for e in (audit or {}).get("emails") or []]


def apply(p: Dict[str, Any], place: Optional[Dict[str, Any]]) -> str:
    """Updates one lead from its Google place. Returns verified | closed | not_found | duplicate | fine_site."""
    from .site_audit import audit_website, classify_url
    from .scoring import score_business
    from .history import domain_of
    from .priority import reprioritize

    pid = p["id"]
    if not place:
        _set_aside(pid, "not_found", "Not found on Google Maps, so the details cannot be confirmed")
        return "not_found"

    status = place.get("businessStatus") or "OPERATIONAL"
    if status in ("CLOSED_PERMANENTLY", "CLOSED_TEMPORARILY"):
        _set_aside(pid, "closed", f"Google Maps says {status.replace('_', ' ').lower()}")
        return "closed"

    gid = place.get("id") or ""
    with get_connection() as conn:
        other = conn.execute(
            "SELECT id FROM prospects WHERE google_place_id = ? AND id != ? LIMIT 1;", (gid, pid)
        ).fetchone()
    if other:
        _set_aside(pid, "duplicate", f"Same Google listing as lead #{other['id']}")
        return "duplicate"

    phone = place.get("internationalPhoneNumber") or place.get("nationalPhoneNumber") or ""
    g_site = place.get("websiteUri") or ""
    if p.get("tier") in NO_SITE_TIERS and (not g_site or classify_url(g_site)[0] == "social_only"):
        from .own_site import find_own_site
        own = find_own_site(p["name"], p.get("city") or "", phone or p.get("phone") or "")
        if own:
            g_site = own
    fields: Dict[str, Any] = {
        "phone": phone,  # Google's number replaces the old one, even when Google has none
        "maps_url": place.get("googleMapsUri") or p.get("maps_url"),
        "rating": place.get("rating"),
        "review_count": place.get("userRatingCount"),
        "address": place.get("formattedAddress") or p.get("address"),
        "google_place_id": gid,
        "verify_status": "verified",
        "verify_note": "Open on Google Maps" if status == "OPERATIONAL" else "Opening soon on Google Maps",
        "verified_at": _now(),
    }

    # Re-audit when Google shows a website we have not checked (or a different one)
    site_changed = bool(g_site) and classify_url(g_site)[0] != "social_only" and (
        p.get("tier") in NO_SITE_TIERS or domain_of(g_site) != domain_of(p.get("website") or "")
    )
    audit_dict = None
    if site_changed:
        audit = audit_website(g_site)
        audit_dict = audit.to_dict()
        b = Business(
            source=p["source"], place_id=p["place_id"], name=p["name"], address=fields["address"] or "",
            phone=phone, website=g_site, rating=fields["rating"], review_count=fields["review_count"],
            business_status=status,
        )
        tier, heat, issues = score_business(b, audit)
        fields.update(website=g_site, tier=tier, heat_score=heat, issues=issues, audit_json=json.dumps(audit_dict))
    elif not g_site and p.get("tier") == "no_website_unverified":
        fields["tier"] = "no_website"  # Google confirms there is no website

    # Keep an email only when the business shows it on its live website
    email = (p.get("email") or "").lower()
    if email and email not in _emails_on_site(p, audit_dict):
        fields["email"] = ""
    elif not email and audit_dict and audit_dict.get("emails"):
        fields["email"] = audit_dict["emails"][0]

    ProspectRepository.update(pid, **fields)
    if fields.get("tier") in ("ok_website", "closed"):
        _set_aside(pid, "fine_site", "Google shows a website that looks fine")
        return "fine_site"
    reprioritize([pid])
    return "verified"


def pending(limit: int) -> List[Dict[str, Any]]:
    """Open leads never checked, or checked too long ago, best first."""
    from database.prospect_repository import ALERTABLE_TIERS, OLD_2022_SQL, skip_sql
    cutoff = _fmt(_now_dt() - timedelta(days=settings.VERIFY_MAX_AGE_DAYS))
    placeholders = ",".join("?" for _ in ALERTABLE_TIERS)
    ssql, sparams = skip_sql()
    focus, focus_params = "", ()
    names = [re.escape(c.split(",")[0].strip().lower()) for c in settings.PROSPECT_FOCUS_CITIES if c.strip()]
    if names:
        focus, focus_params = "(lower(city) REGEXP ?) DESC, ", ("^(" + "|".join(names) + r")\b",)
    if settings.LEAD_FOCUS == "old_india":
        # Old websites in India (2022 or older) first, then other Indian websites, then the rest
        focus += (f"(country_code = '91' AND tier IN ('weak_website','broken_website') AND {OLD_2022_SQL}) DESC, "
                  "(country_code = '91' AND tier IN ('weak_website','broken_website')) DESC, ")
    with get_connection() as conn:
        rows = conn.execute(
            f"""SELECT * FROM prospects
                WHERE status IN ('new','alerted') AND tier IN ({placeholders}) AND {ssql}
                  AND (verify_status IS NULL OR verify_status != 'verified' OR verified_at < ?)
                ORDER BY {focus}priority DESC, heat_score DESC, id ASC LIMIT ?;""",
            (*ALERTABLE_TIERS, *sparams, cutoff, *focus_params, limit),
        ).fetchall()
    return [ProspectRepository._decode(r) for r in rows]


def verify_open(limit: Optional[int] = None) -> Dict[str, int]:
    """Verifies up to `limit` open leads, keeping PLACES_SEARCH_RESERVE calls for new searches."""
    source = GooglePlacesSource()
    out: Counter = Counter()
    if not source.is_configured():
        out["no_key"] = 1
        return dict(out)
    budget = source.remaining_budget() - settings.PLACES_SEARCH_RESERVE
    if settings.PLACES_DAILY_CALL_LIMIT:
        day_left = settings.PLACES_DAILY_CALL_LIMIT - ProspectRepository.get_day_calls(PLACES_API)
        budget = min(budget, day_left - settings.PLACES_DAILY_SEARCH_RESERVE)
    limit = min(limit or settings.PLACES_VERIFY_PER_RUN, max(0, budget))
    for p in pending(limit):
        try:
            place = lookup(p, source.api_key)
        except Exception as e:  # network or API error: stop, try again next run
            logger.warning(f"Verification stopped: {e}")
            out["errors"] += 1
            break
        out[apply(p, place)] += 1
    return dict(out)


def counts() -> Dict[str, int]:
    """Open leads by verification state, for the dashboard."""
    from database.prospect_repository import ALERTABLE_TIERS, CONTACT_SQL
    cutoff = _fmt(_now_dt() - timedelta(days=settings.VERIFY_MAX_AGE_DAYS))
    placeholders = ",".join("?" for _ in ALERTABLE_TIERS)
    with get_connection() as conn:
        open_rows = conn.execute(
            f"""SELECT SUM(verify_status = 'verified' AND verified_at >= ?) AS checked,
                       SUM(verify_status = 'verified' AND verified_at >= ? AND NOT {CONTACT_SQL}) AS no_contact,
                       SUM(verify_status = 'verified' AND verified_at >= ? AND {CONTACT_SQL}
                           AND tier IN ('weak_website','broken_website') AND COALESCE(review_count, 0) < ?) AS few_reviews,
                       COUNT(*) AS total
                FROM prospects WHERE status IN ('new','alerted') AND tier IN ({placeholders});""",
            (cutoff, cutoff, cutoff, settings.OLD_SITE_MIN_REVIEWS, *ALERTABLE_TIERS),
        ).fetchone()
        aside = dict(conn.execute(
            "SELECT verify_status, COUNT(*) FROM prospects WHERE status = 'ignored' AND verify_status IN ('closed','not_found','duplicate','fine_site') GROUP BY 1;"
        ).fetchall())
    checked = open_rows["checked"] or 0
    no_contact = open_rows["no_contact"] or 0
    few_reviews = (open_rows["few_reviews"] or 0) if settings.OLD_SITE_MIN_REVIEWS else 0
    return {
        "verified": checked - no_contact - few_reviews,
        "no_contact": no_contact,  # open on Google Maps but no phone, email or social profile: hidden
        "few_reviews": few_reviews,  # old website but fewer Google reviews than OLD_SITE_MIN_REVIEWS: hidden
        "min_reviews": settings.OLD_SITE_MIN_REVIEWS,
        "waiting": (open_rows["total"] or 0) - checked,
        "closed": aside.get("closed", 0),
        "not_found": aside.get("not_found", 0),
        "duplicate": aside.get("duplicate", 0),
        "key": bool(settings.GOOGLE_PLACES_API_KEY),
    }
