"""
Re-checks saved open leads against the live web:
- leads with no website (or only a social page): looks for their own site (prospector/own_site.py)
- leads with a website: re-audits it, so 'coming soon' / parked pages, forwarded domains and
  footer years are read correctly
Findings, tier and score are rewritten; history notes (online since, last update) are kept.
"""

import json
import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from database.db import get_connection
from database.prospect_repository import ProspectRepository, ALERTABLE_TIERS, CONTACT_SQL, _now
from .own_site import find_own_site
from .priority import reprioritize
from .scoring import score_business
from .site_audit import audit_website, classify_url
from .sources import Business

logger = logging.getLogger("prospector.recheck")
NO_SITE = ("no_website", "no_website_unverified", "social_only")
HISTORY_PREFIXES = ("Website not updated since", "Online since")


def _open_with_contact(where: str = "1=1") -> List[Dict[str, Any]]:
    placeholders = ",".join("?" for _ in ALERTABLE_TIERS)
    with get_connection() as conn:
        ids = [r[0] for r in conn.execute(
            f"SELECT id FROM prospects WHERE status IN ('new','alerted') AND tier IN ({placeholders}) "
            f"AND {CONTACT_SQL} AND {where};", ALERTABLE_TIERS)]
    return [ProspectRepository.get(i) for i in ids]


def _recheck_one(p: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """New fields for this lead, or None when nothing changes."""
    website = p.get("website") or ""
    socials = list(p.get("socials") or [])
    if p["tier"] in NO_SITE:
        own = find_own_site(p["name"], p.get("city") or "", p.get("phone") or "")
        if not own:
            return None
        if website and classify_url(website)[0] == "social_only":
            socials = list(dict.fromkeys(socials + [website]))
        website = own
    if not website:
        return None
    audit = audit_website(website, pagespeed_key="")
    b = Business(source=p["source"], place_id=p["place_id"], name=p["name"], address=p.get("address") or "",
                 phone=p.get("phone") or "", website=website, rating=p.get("rating"),
                 review_count=p.get("review_count"), business_status="OPERATIONAL", socials=socials)
    tier, heat, issues = score_business(b, audit)
    if tier == "unchecked":
        return None  # site blocked the check: keep what we had
    history = [i for i in (p.get("issues") or []) if i.startswith(HISTORY_PREFIXES)]
    fields = {"website": website, "tier": tier, "heat_score": heat, "issues": issues + history,
              "audit_json": json.dumps(audit.to_dict())}
    if not p.get("email") and audit.emails:
        fields["email"] = audit.emails[0]
    if socials != list(p.get("socials") or []):
        fields["socials"] = socials
    return fields


def recheck_open_leads(limit: Optional[int] = None) -> Dict[str, int]:
    leads = _open_with_contact()[: limit or None]
    out: Counter = Counter()
    changed: List[int] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for p, fields in zip(leads, pool.map(_recheck_one, leads)):
            if not fields:
                out["unchanged"] += 1
                continue
            socials = fields.pop("socials", None)
            ProspectRepository.update(p["id"], **fields)
            if socials is not None:
                with get_connection() as conn:
                    conn.execute("UPDATE prospects SET socials = ? WHERE id = ?;", (json.dumps(socials), p["id"]))
                    conn.commit()
            changed.append(p["id"])
            if fields["tier"] in ("ok_website", "closed"):
                with get_connection() as conn:
                    conn.execute(
                        "UPDATE prospects SET status='ignored', priority=0, verify_status='fine_site', "
                        "verify_note='Website looks fine on a re-check', verified_at=? WHERE id=?;", (_now(), p["id"]))
                    conn.commit()
                out["site looks fine, set aside"] += 1
            elif p["tier"] in NO_SITE and fields["tier"] not in NO_SITE:
                out["own website found"] += 1
            elif any(i.startswith("Website still shows") for i in fields["issues"]):
                out["placeholder page"] += 1
            else:
                out["findings refreshed"] += 1
    if changed:
        reprioritize(changed)
    out["checked"] = len(leads)
    return dict(out)
