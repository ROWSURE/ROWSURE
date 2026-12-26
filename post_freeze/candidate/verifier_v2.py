"""Experimental verifier. Select using text and geometry, then consult the amount."""

from dataclasses import dataclass
import re
import unicodedata

from rowsure.adapters import (
    amount,
    basis_matches,
    column_key,
    has,
    has_currency,
    label_key,
    programme_matches,
    read_scope_matches,
    title_key,
)
from rowsure.reader import recover_primary
from .layout_v2 import words_in

YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?:\s*[-–—/]\s*(?:\d{4}|\d{2}))?(?!\d)")
GROUP = re.compile(r"\b(?:boys?|girls?|men|women|male|female)\b", re.I)


def years(s):
    values = set()
    for x in YEAR.findall(s):
        digits = re.sub(r"\D", "", x)
        values.add(digits[:4] + digits[-2:] if len(digits) == 8 else digits)
    return {
        v for v in values if len(v) > 4 or not any(len(w) > 4 and w.startswith(v) for w in values)
    }


def groups(s):
    return {v.lower().rstrip("s") for v in GROUP.findall(s)}


def scope(q, local, whole):
    title = q.table_title or ""
    if not all((q.programme, q.currency, q.basis)) or re.search(
        r"\b(?:ignore|override)\s+(?:all|previous|instructions)\b", whole, re.I
    ):
        return False
    programmes = set(re.findall(r"\b(?:ug|pg)\b", local.lower()))
    if len(programmes) > 1:
        return False
    for parse in (years, groups):
        wanted, near, all_seen = map(parse, (title, local, whole))
        if len(wanted) > 1 or len(near) > 1 or not wanted <= near:
            return False
        if len(all_seen) > 1 and (not wanted or near != wanted):
            return False
        if not near and all_seen and parse is groups:
            return False
    if not title_key(title) or not has(title_key(local), title_key(title)):
        return False
    identifiers = set(re.findall(r"\btable\s+([a-z]|\d+)\b", local.lower()))
    requested = set(re.findall(r"\btable\s+([a-z]|\d+)\b", title.lower()))
    if identifiers and identifiers != requested:
        return False
    if not programme_matches(local, q.programme) or not basis_matches(local, q.basis):
        return False
    if not has_currency(local.replace("¥", ""), q.currency) or re.search(
        r"[$€£]|\b(?:USD|GBP|EUR)\b", local, re.I
    ):
        return False
    periods = set(re.findall(r"\b(?:per|each)\s+(semester|year|month)\b", local.lower()))
    if re.search(r"\bannual(?:ly)?\s+(?:fee|charge)", local, re.I):
        periods.add("year")
    return not periods or periods == {q.basis}


@dataclass(frozen=True)
class Result:
    status: str = "REVIEW"
    reason: str = "NO_ADDRESS"
    value: str | None = None
    source: str | None = None
    bounds: tuple | None = None


def value(adapter, raw):
    # Retain signs, currency, scale and decimals. Never infer a missing symbol.
    raw = "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in (raw or ""))
    return amount(adapter, raw), tuple(re.findall(r"[$₹€£%]", raw))


def path_key(path):
    return column_key(" ".join(path))


def matches(path, column):
    if not path or not column:
        return False
    return column_key(column) in (path_key(path), column_key(path[-1]))


def confirm(layout, cell, target):
    parts = []
    for region, old in cell.spans:
        if not layout.span_agrees(region):
            return False
        new = layout.reread(region)
        if not new:
            return False
        # Do not replace a different explicit category, number or period.
        for pattern in (r"\d+", r"\b(?:odd|even|annual|semester|hosteller|day|non)\b"):
            if not set(re.findall(pattern, old.lower())) <= set(re.findall(pattern, new.lower())):
                return False
        if not words_in(layout.words, region):
            return False
        parts.append(new)
    return matches(parts, target)


def address(q, layout):
    if q.is_table_crop or q.mode == "common":
        return None, "DISABLED"
    if not q.row or not q.column:
        return None, "NO_ROW_OR_COLUMN"
    if q.mode == "question" and q.adapter == "generic_lookup":
        eligible = layout.cells
    else:
        eligible = [c for c in layout.cells if scope(q, c.scope, layout.page_text)]
    if not eligible:
        return None, "NOTICE_NOT_CONFIRMED"
    if len({c.address.rsplit("/", 2)[0] for c in eligible}) > 1:
        return None, "AMBIGUOUS_TABLE"
    rows = [c for c in eligible if label_key(c.row) == label_key(q.row)]
    if not rows:
        # Reread weak stubs only. Never use an amount to choose a row.
        for c in eligible:
            stub = words_in(layout.words, c.row_box)
            if not stub or any(w.confidence is None or w.confidence < 65 for w in stub):
                if label_key(layout.reread(c.row_box)) == label_key(q.row):
                    rows.append(c)
    direct = [c for c in rows if matches(c.path, q.column)]
    if len(direct) > 1:
        return None, "AMBIGUOUS"
    if direct:
        c = direct[0]
        if c.shifted or (len(c.path) > 1 and column_key(c.path[-1]) != column_key(q.column)):
            if not confirm(layout, c, q.column):
                return None, "UNCONFIRMED_PATH"
            kind = "RECONSTRUCTED"
        else:
            kind = "ORIGINAL"
    else:
        hits = [c for c in rows if c.spans and confirm(layout, c, q.column)]
        if len(hits) != 1:
            return None, "NO_UNIQUE_PATH"
        c = hits[0]
        # A local reread of one existing leaf does not create a new column.
        kind = "RECONSTRUCTED" if len(c.spans) > 1 else "REREAD"
    if not c.geometry:
        return None, "GEOMETRY"
    return c, kind


def verify(q, layout, reader):
    if (q.page_hash, q.page_id, q.run_id) != (
        layout.page.page_hash,
        layout.page.page_id,
        layout.page.run_id,
    ):
        return (Result(reason="PROVENANCE"),) * 3
    question = q.mode == "question"
    if question:
        # A generic question has no supplied row for OCR alone. Treat reader
        # labels as hypotheses only when the question literally names both.
        if not has(q.question, reader.row) or not has(q.question, reader.column):
            return Result(reason="NO_ROW"), *(Result(reason="UNBOUND_QUESTION"),) * 2
        q = q.model_copy(update=dict(row=reader.row, column=reader.column))
    cell, kind = address(q, layout)
    o = Result(reason=kind)
    if cell is None:
        return (Result(reason="NO_ROW") if question else o), o, o
    printed = value(q.adapter, cell.printed)
    if printed[0] is None:
        return (Result(reason="UNREADABLE"),) * 3
    accepted = Result("ACCEPT", kind, cell.printed, cell.address, cell.bounds)
    o = Result(reason="NO_ROW") if question else accepted

    def held(reason):
        return o, Result(reason=reason), Result(reason=reason)

    if (reader.request_id, reader.page_hash, reader.run_id, reader.arm) != (
        q.request_id,
        q.page_hash,
        q.run_id,
        "B1",
    ):
        return held("PROVENANCE")
    if reader.status != "ok" or reader.fault or reader.hit_cap:
        return held("READER_FAULT")
    if label_key(reader.row) != label_key(q.row) or column_key(reader.column) != column_key(
        q.column
    ):
        return held("READER_ADDRESS")
    if not question and not has(title_key(reader.title), title_key(q.table_title)):
        return held("TITLE")
    if question and reader.title and not has(title_key(cell.scope), title_key(reader.title)):
        return held("TITLE")
    for pattern in (
        r"\btable\s+(?:[a-z]|\d+)\b",
        r"\b(?:ug|pg)\b",
        r"\bper (?:month|year|semester)\b",
    ):
        if not set(re.findall(pattern, (reader.title or "").lower())) <= set(
            re.findall(pattern, cell.scope.lower())
        ):
            return held("TITLE_CONFLICT")
    if not years(reader.title or "") <= years(cell.scope) or not groups(
        reader.title or ""
    ) <= groups(cell.scope):
        return held("TITLE_SCOPE")
    if not read_scope_matches(reader, q, cell.scope):
        return held("UNIT")
    read = recover_primary(q, reader)
    hits = [c for c in read.cells if column_key(c.column) == column_key(q.column)]
    if len(hits) != 1 or hits[0].scale_text or hits[0].sign == "negative":
        return held("READER_PATH")
    if any(value(q.adapter, x) != printed for x in (read.primary, hits[0].raw)):
        return held("VALUE")
    return o, (Result(reason="STACKED") if kind == "RECONSTRUCTED" else accepted), accepted
