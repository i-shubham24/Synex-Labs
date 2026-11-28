"""
Finds a business's own website when its map listing has none, or only a social page.

Listings often miss the site (Hotel Magnum in Amritsar listed only Instagram, yet runs
hotelmagnum.com). We try a few domains built from the business name and accept one only
when the page shows the business's phone number, or its name together with its city, so a
same-named business elsewhere is never matched.
"""

import logging
import re
from typing import List, Optional

import requests

logger = logging.getLogger("prospector.own_site")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
TLDS = (".com", ".in", ".co.in")


def candidates(name: str) -> List[str]:
    base = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", (name or "").lower()).replace("&", " and ")
    words = re.findall(r"[a-z0-9]+", base)
    joined = "".join(words)
    if len(joined) < 6 or len(joined) > 40:
        return []  # too short to be distinctive, or too long to be a real domain
    stems = list(dict.fromkeys([joined, "-".join(words)]))
    return [f"{stem}{tld}" for stem in stems for tld in TLDS]


def _fetch(domain: str):
    for scheme in ("https://", "http://"):
        try:
            resp = requests.get(scheme + domain + "/", headers=HEADERS, timeout=8, allow_redirects=True,
                                verify=scheme == "https://")
            if resp.status_code < 400:
                return resp.url, resp.text[:800_000]
        except requests.RequestException:
            continue
    return None, ""


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def find_own_site(name: str, city: str, phone: str = "") -> Optional[str]:
    """URL of the business's own website, or None when no candidate clearly belongs to it."""
    city_word = _norm((city or "").split(",")[0])
    name_norm = _norm(re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", name or ""))
    phones = {d[-8:] for d in (re.sub(r"\D", "", x) for x in re.split(r"[;,/]", phone or "")) if len(d) >= 8}
    for domain in candidates(name):
        url, html = _fetch(domain)
        if not url:
            continue
        text = _norm(re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html))
        digits = re.sub(r"\D", "", html)
        phone_match = any(p in digits for p in phones)
        name_match = bool(name_norm) and name_norm in text
        city_match = bool(city_word) and city_word in text
        if (phone_match and (city_match or name_match)) or (name_match and city_match):
            logger.info(f"Own website found for {name}: {url}")
            return url
    return None
