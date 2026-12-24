"""Adapter-specific printed-number grammars."""

import re
import unicodedata
from decimal import Decimal

PLAIN = r"(?:0|[1-9][0-9]*)"
WESTERN = r"[1-9][0-9]{0,2}(?:,[0-9]{3})+"
INDIAN = r"[1-9][0-9]?(?:,[0-9]{2})*,[0-9]{3}"


def campus_fee(raw: str | None) -> int | None:
    if raw is None or len(raw) > 80:
        return None
    value = unicodedata.normalize("NFC", raw).strip().removeprefix("₹").strip()
    match = re.fullmatch(rf"({PLAIN}|{WESTERN}|{INDIAN})(?:(\.[0-9]{{2}})|(/-))?", value)
    if not match:
        return None
    return int(match[1].replace(",", "")) * 100 + int((match[2] or ".00")[1:])


def generic_lookup(raw: str | None) -> tuple[Decimal, str] | None:
    if raw is None or len(raw) > 80:
        return None
    value = unicodedata.normalize("NFC", raw).strip()
    negative = value.startswith("(") and value.endswith(")")
    if negative:
        value = value[1:-1]
    match = re.fullmatch(rf"([+\-]?)([$₹€£]?)([0-9]+|{WESTERN})(\.[0-9]+)?(%?)", value)
    if not match or (negative and match[1]) or (match[2] and match[5]):
        return None
    number = Decimal(match[3].replace(",", "") + (match[4] or ""))
    if negative or match[1] == "-":
        number = number.copy_negate()
    return number, match[2] + match[5]


def parse(adapter, raw):
    return campus_fee(raw) if adapter == "campus_fee" else generic_lookup(raw)
