"""
Phone numbers for outreach.

Business listings (OpenStreetMap especially) often hold several numbers in one field, landlines,
local numbers without an area code, or numbers that are years out of date. This module splits and
normalises them, tells mobiles (which can be on WhatsApp) from landlines and toll-free numbers, and
picks the number to contact, preferring what the business shows on its own website.
"""

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

# Area codes for Indian cities, used when a listing gives only the local number
INDIA_STD = {
    "mumbai": "22", "new delhi": "11", "delhi": "11", "bengaluru": "80", "bangalore": "80",
    "chennai": "44", "hyderabad": "40", "kolkata": "33", "pune": "20", "ahmedabad": "79",
    "jaipur": "141", "amritsar": "183", "chandigarh": "172", "lucknow": "522", "ludhiana": "161",
    "surat": "261", "indore": "731", "nagpur": "712", "kochi": "484",
}

# Calling codes of the countries we search (longest first where prefixes overlap) and their
# national number lengths
KNOWN_CODES = ("971", "91", "61", "41", "44", "1")
NATIONAL_LEN = {"91": (10,), "971": (8, 9), "61": (9,), "41": (9,), "44": (10,), "1": (10,)}

SPLIT_RE = re.compile(r"\s*(?:[;,|/]|\bor\b|\band\b)\s*", re.I)


@dataclass
class Phone:
    digits: str          # international digits without "+", e.g. 919819188371
    kind: str            # mobile | landline | tollfree | unknown
    source: str = ""     # whatsapp (a WhatsApp link) | website (their own site) | listing (map data)

    @property
    def whatsapp_ok(self) -> bool:
        # A WhatsApp link on their own site is proof, even for a landline (WhatsApp Business)
        return self.source == "whatsapp" or self.kind in ("mobile", "unknown")

    @property
    def display(self) -> str:
        d = self.digits
        if d.startswith("91") and len(d) == 12:
            n = d[2:]
            return f"+91 {n[:5]} {n[5:]}" if self.kind == "mobile" else f"+91 {n}"
        return "+" + d


def _area_group(raw: str, cc: str):
    """First digit group after the country code, as (digits without trunk 0, had a trunk 0)."""
    tokens = re.findall(r"\d+", raw)
    if raw.lstrip().startswith(("+", "00")) and tokens:
        first = tokens[0][2:] if tokens[0].startswith("00") else tokens[0]
        if first != cc:
            return None, False  # written without a space after the country code
        tokens = tokens[1:]
    if len(tokens) < 2:
        return None, False
    return tokens[0].lstrip("0"), tokens[0].startswith("0")


def _kind(cc: str, n: str, raw: str) -> Optional[str]:
    if cc == "91":
        if n.startswith(("1800", "1860")):
            return "tollfree"
        if len(n) != 10:
            return None
        if n[0] in "12345":
            return "landline"
        area, trunk = _area_group(raw, cc)
        if area and trunk and 2 <= len(area) <= 4 and area[0] != "9" and n.startswith(area):
            return "landline"  # written like 0731-2xxxxxx
        if (n[:2] == "80" and n[2] in "2346") or (n[:2] == "79" and n[2] in "246"):
            return "landline"  # Bengaluru / Ahmedabad landlines
        return "mobile"
    if cc == "971":
        if n.startswith(("800", "600")):
            return "tollfree"
        if n.startswith("5") and len(n) == 9:
            return "mobile"
        return "landline" if len(n) == 8 else None
    if cc == "61":
        if n.startswith(("1300", "1800", "13")):
            return "tollfree"
        if len(n) != 9:
            return None
        return "mobile" if n.startswith("4") else "landline"
    if cc == "41":
        if n.startswith(("800", "84", "90")):
            return "tollfree"
        if len(n) != 9:
            return None
        return "mobile" if n[:2] in ("75", "76", "77", "78", "79") else "landline"
    if cc == "44":
        if n.startswith(("800", "808")):
            return "tollfree"
        return "mobile" if n.startswith("7") and len(n) == 10 else "landline"
    return "unknown"


def parse_one(text: str, city: str = "", source: str = "listing") -> Optional[Phone]:
    raw = (text or "").strip()
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 6:
        return None
    if raw.startswith("+") or raw.startswith("00"):
        if raw.startswith("00"):
            digits = digits[2:]
        cc = next((c for c in KNOWN_CODES if digits.startswith(c)), None)
        if not cc:
            return Phone(digits, "unknown", source) if 8 <= len(digits) <= 15 else None
        national = digits[len(cc):]
    else:
        from .links import country_code_for
        cc = country_code_for(city)
        if not cc:
            return None
        national = digits
        if national.startswith(cc) and len(national) - len(cc) in NATIONAL_LEN.get(cc, ()):
            national = national[len(cc):]  # written like 919876543210, without the "+"
    national = national.lstrip("0")  # trunk prefix, as in +91-080... or 022-...
    if cc == "91" and len(national) < 10:
        low = (city or "").lower()
        std = next((code for name, code in INDIA_STD.items() if name in low), None)
        if std and len(std) + len(national) == 10 and national[0] in "23456":
            national = std + national  # local landline number without its area code
    kind = _kind(cc, national, raw)
    return Phone(cc + national, kind, source) if kind else None


def parse_all(field: Optional[str], city: str = "", source: str = "listing") -> List[Phone]:
    """Every valid number in a field such as '+91 98xxx xxxxx; 022-2556 5041/5051'."""
    out: List[Phone] = []
    for part in SPLIT_RE.split(field or ""):
        ph = parse_one(part, city, source)
        if ph and all(ph.digits != o.digits for o in out):
            out.append(ph)
    return out


def prospect_phones(p: Dict[str, Any]) -> List[Phone]:
    """All valid numbers on a prospect (after the Google Maps check, the number Google shows)."""
    return parse_all(p.get("phone"), p.get("city") or "", "listing")


def whatsapp_number(p: Dict[str, Any]) -> Optional[Phone]:
    return next((ph for ph in prospect_phones(p) if ph.whatsapp_ok), None)


def call_number(p: Dict[str, Any]) -> Optional[Phone]:
    phones = prospect_phones(p)
    return next((ph for ph in phones if ph.kind in ("mobile", "unknown")), phones[0] if phones else None)
