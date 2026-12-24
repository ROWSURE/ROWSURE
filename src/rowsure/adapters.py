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


def _benchmark_item(raw, *, prefix, run_id, page_hash, page_id, arm="F"):
    from rowsure.contracts import Gold, Request

    item_id = str(raw.get("id") or raw.get("question_id") or "item")
    req_id = f"{prefix}-{item_id}"
    question = str(raw["question"]).strip()
    request = Request(
        run_id=run_id,
        page_hash=page_hash,
        arm=arm,
        request_id=req_id,
        page_id=page_id,
        adapter="generic_lookup",
        mode="question",
        question=question,
        is_table_crop=False,
    )
    ans = raw.get("answer")
    value = None if ans is None else str(ans)
    gold = Gold(
        run_id=run_id,
        page_hash=page_hash,
        arm=arm,
        request_id=req_id,
        truth_source="published",
        readable=bool(raw.get("readable", True)),
        family_id=str(raw.get("family_id") or prefix),
        parent_id=str(raw.get("parent_id") or page_id),
        source_cell=[str(c) for c in raw.get("source_cell", [])],
        value=value,
        answerable=bool(raw.get("answerable", value is not None)),
    )
    return request, gold


def fintabnetqa_item(raw, *, run_id, page_hash, page_id, arm="F"):
    """Build an isolated question-mode Request and Gold pair from a FinTabNetQA record."""
    return _benchmark_item(
        raw, prefix="fintabnetqa", run_id=run_id, page_hash=page_hash, page_id=page_id, arm=arm
    )


def torque_item(raw, *, run_id, page_hash, page_id, arm="F"):
    """Build an isolated question-mode Request and Gold pair from a TORQUE record."""
    return _benchmark_item(
        raw, prefix="torque", run_id=run_id, page_hash=page_hash, page_id=page_id, arm=arm
    )
