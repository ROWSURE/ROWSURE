"""Typed comparison keys and conservative support boundaries."""

import re
import unicodedata
from rowsure.amounts import campus_fee, generic_lookup


def key(text):
    return " ".join(unicodedata.normalize("NFC", text or "").casefold().split())


def kind(raw):
    if raw is None or not raw.strip():
        return "blank"
    if key(raw) == "nil":
        return "nil"
    if key(raw) in ("-", "–", "—"):
        return "dash"
    value = campus_fee(raw)
    if value is None:
        return "unreadable"
    return "zero" if value == 0 else "amount"


def valid_task(q):
    if q.is_table_crop:
        return False
    if q.adapter == "campus_fee":
        return (
            q.currency == "INR"
            and q.basis in ("admission", "semester", "year")
            and bool(key(q.programme))
            and bool(key(q.row))
        )
    return q.mode in ("question", "row", "specific", "common")


def has(text, label):
    return bool(key(label) and re.search(r"(?<!\w)" + re.escape(key(label)) + r"(?!\w)", key(text)))


def context(q, text):
    if not valid_task(q):
        return False
    return all(has(text, word) for word in (q.programme, q.basis, q.currency) if word)


def amount(adapter, raw):
    if not raw or len(raw) > 80:
        return None
    return campus_fee(raw) if adapter == "campus_fee" else generic_lookup(raw)
