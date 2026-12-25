"""Optional page-wide title evidence for a decision already made by S."""
import re
import unicodedata

YEAR = re.compile(r"(?<!\d)(\d{4})\s*[-–—]\s*(\d{4}|\d{2})(?!\d|,\d)")
STOP = {"a", "an", "the", "of", "and", "for", "in", "to", "on", "per", "table", "fee", "fees"}


def evidence(text):
    text = unicodedata.normalize("NFKC", text or "").casefold()
    years = set()
    for start, end in YEAR.findall(text):
        if len(end) == 2:
            end = str(int(start) + 1) if str(int(start) + 1).endswith(end) else start[:2] + end
        years.add((start, end))
    return years, set(re.findall(r"[^\W_]+", YEAR.sub(" ", text))) - STOP


def notice_check(decision, request, witness):
    if decision.status != "ACCEPT":
        return decision
    years, words = evidence(request.table_title)
    printed, visible = evidence(witness.raw_text)
    if years <= printed and words <= visible:
        return decision
    return decision.model_copy(update=dict(status="REVIEW", reasons=["NOTICE_NOT_CONFIRMED"],
                                           value=None, sources=[]))
