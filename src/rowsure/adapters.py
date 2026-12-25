"""Typed comparison keys and conservative support boundaries."""

import re
import unicodedata
from rowsure.amounts import campus_fee, generic_lookup


def key(text):
    return " ".join(unicodedata.normalize("NFC", text or "").casefold().split())


_CURRENCY_MARK = re.compile(r"[₹¥]|(?<!\w)(?:inr|rs\.?(?!\w)|rupees)(?!\w)", re.I)
_RUPEE_MARK = re.compile(r"₹|\b(?:inr|rs|rupees?)\b", re.I)
_TITLE_MARKER = re.compile(r"^(?:[•●▪·]+\s*|(?:eo|o)\s+|\([ivxlcdm\d]+\)\s*|[ivxlcdm\d]+[.)]\s+)", re.I)
_SEMESTER = re.compile(r'\b(viii|vii|vi|iv|iii|ii|v|i|[1-8])(?:st|nd|rd|th)?\s*sem(?:ester)?\b')
_SEMESTER_NUMBERS = dict(zip(('i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii'), '12345678'))
_DEGREE = re.compile(r'\b([bm])\s*tech\b')


def title_key(text):
    value = unicodedata.normalize("NFKC", text or "").casefold().strip()
    value = _TITLE_MARKER.sub("", value).strip()
    value = _CURRENCY_MARK.sub(" inr ", value)
    return " ".join(re.findall(r"[^\W_]+", value))


def label_key(text):
    value = unicodedata.normalize("NFKC", text or "").casefold().strip()
    value = re.sub(r"^(?:\d+|[a-z])[.)]\s*(?=[a-z])", "", value)
    return _label_tokens(value)


def _label_tokens(text):
    return ' '.join(re.findall(r'[^\W_]+', _CURRENCY_MARK.sub(' inr ', text)))


def column_key(text):
    normalized = _label_tokens(unicodedata.normalize('NFKC', text or '').casefold())
    return _SEMESTER.sub(lambda m: _SEMESTER_NUMBERS.get(m[1], m[1]) + ' semester', normalized)


def serial_column(text):
    return column_key(text) in {'s no', 'sno', 'sr no', 'sl no', 'sn', 'serial no', 'serial number'}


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
    return programme_matches(text, q.programme) and basis_matches(text, q.basis) and (
        not key(q.currency) or has_currency(text, q.currency)
    )


def programme_matches(text, programme):
    target = _DEGREE.sub(r'\1tech', _label_tokens(key(programme)))
    if not target:
        return True
    visible = _DEGREE.sub(r'\1tech', _label_tokens(key(text)))
    if target == 'all non executive':
        return bool(re.search(r'\b(?:non executive|except executive|except working professionals?)\b', visible))
    return has(visible, target)


def basis_matches(text, basis):
    if not key(basis):
        return True
    if key(basis) == 'semester':
        normalized = column_key(text)
        return has(normalized, 'semester') or has(normalized, 'semesters') or has(normalized, 'sem')
    return has(label_key(text), label_key(basis))


def read_scope_matches(read, q, text):
    if key(q.basis):
        basis = (read.basis or '').strip().casefold()
        if basis != key(q.basis) and not (
            key(q.basis) == 'semester' and re.fullmatch(r'(?:per\s+)?sem(?:ester)?\.?', basis)
        ):
            return False
    if not key(q.currency):
        return True
    currency = key(read.currency).rstrip('.')
    if key(q.currency) != 'inr':
        return currency == key(q.currency)
    return currency in {'inr', 'rs', 'rupee', 'rupees', '₹'} or (
        currency == '¥' and has_currency(text, q.currency)
    )


def has_currency(text, currency):
    if key(currency) == 'inr':
        visible = text or ''
        if _RUPEE_MARK.search(visible):
            return True
        if '¥' not in visible or re.search(r'\b(?:jpy|japanese yen)\b', visible, re.I):
            return False
        if re.search(r'¥\s*\d[\d,.]*\s*(?:lacs?|lakhs?)\b', visible, re.I):
            return True
        area = label_key(visible)
        return bool(re.search(r'\b(?:india|indian)\b', area) and re.search(r'\bfees?\b', area))
    return has(text, currency)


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
