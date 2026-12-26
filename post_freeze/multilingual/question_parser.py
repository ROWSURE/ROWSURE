"""Closed vocabulary for campus fee questions. No edits to source text."""

import re
import unicodedata
from dataclasses import dataclass

VERSION = "1.0"
VOCAB = {
    "programme": {
        "UG": "ug|u.g.|undergraduate|स्नातक|यूजी|यू जी|snatak",
        "PG": "pg|p.g.|postgraduate|स्नातकोत्तर|पीजी|पी जी",
        "B.Tech": "b.tech|btech|बीटेक|बी टेक",
        "M.Tech": "m.tech|mtech|एमटेक|एम टेक",
    },
    "fee_row": {
        "Residence charge": "residence charge|आवास शुल्क|awas shulk|aavaas shulk|avaas shulk",
        "Seat rent": "seat rent|सीट किराया|सीट का किराया|seat ka kiraya|seat kiraya",
        "Seat rental": "seat rental|सीट रेंटल",
        "Seat rental fee": "seat rental fee|सीट रेंटल शुल्क",
        "Hostel fee": "hostel fee|hostel fees|छात्रावास शुल्क|हॉस्टल फीस|hostel ki fees|hostel shulk",
        "Hostel deposit": "hostel deposit|छात्रावास जमा राशि|हॉस्टल डिपॉजिट|hostel jama rashi",
        "Security deposit": "security deposit|सुरक्षा जमा|सुरक्षा जमा राशि|suraksha jama",
        "Tuition fee": "tuition fee|tuition fees|शिक्षण शुल्क|ट्यूशन फीस|tuition ki fees|shikshan shulk",
        "Mess advance": "mess advance|भोजन अग्रिम|मेस अग्रिम|mess agrim",
        "Library fee": "library fee|पुस्तकालय शुल्क|library shulk",
        "Internet fee": "internet fee|इंटरनेट शुल्क|internet shulk",
    },
    "period": {
        "semester": "semester|sem|सेमेस्टर|सत्र|semestar",
        "year": "per year|annual|annually|yearly|प्रति वर्ष|हर साल|वार्षिक|har saal|saalana|salana|prati varsh",
        "month": "per month|monthly|मासिक|हर महीने|har mahine",
    },
    "currency": {
        "INR": "inr|₹|rs.|rs|rupees|रुपये|रुपए|रुपया|rupaye|rupay",
        "USD": "usd|$|dollars|डॉलर|dollar",
    },
}
for letter, hi in zip("ABCDEF", ("ए", "बी", "सी", "डी", "ई", "एफ")):
    VOCAB.setdefault("column", {})["Plan " + letter] = (
        f"plan {letter}|प्लान {letter}|योजना {letter}|प्लान {hi}|योजना {hi}"
    )
FIELDS = (*VOCAB, "year")


@dataclass(frozen=True)
class Normalized:
    original: str
    text: str
    offsets: tuple

    def span(self, start, end):
        return self.offsets[start][0], self.offsets[end - 1][1]


def normalize(s):
    chars = []
    offsets = []
    for match in re.finditer(r"\s+|[^\s][\u0300-\u036f\u093c]*", s):
        raw = match.group()
        token = " " if raw.isspace() else unicodedata.normalize("NFC", raw).casefold()
        for ch in token:
            chars.append(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch)
            offsets.append(match.span())
    return Normalized(s, "".join(chars), tuple(offsets))


def pattern(aliases):
    variants = sorted({normalize(a).text for a in aliases.split("|")}, key=len, reverse=True)
    edge = r"[\w\u0900-\u0963]"
    return re.compile(
        "(?<!" + edge + ")(?:" + "|".join(map(re.escape, variants)) + ")(?!" + edge + ")"
    )


LEX = [
    (field, key, pattern(aliases))
    for field, entries in VOCAB.items()
    for key, aliases in entries.items()
    if key not in ("INR", "USD")
]
LEX.extend(
    ("currency", key, pattern(aliases.replace("₹|", "").replace("$|", "")))
    for key, aliases in VOCAB["currency"].items()
)
LEX.extend([("currency", "INR", re.compile("₹")), ("currency", "USD", re.compile(r"\$"))])
YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?:\s*[-–—/]\s*(\d{4}|\d{2}))?(?!\d)")
NEGATION = pattern(
    "not|no|except|without|never|don't|isn't|excluding|नहीं|नही|मत|छोड़कर|बिना|nahi|nahin|nhi|mat|bina"
)
ALTERNATIVE = pattern("or|versus|vs|या|ya|aur|and|और")
DEPOSIT = pattern("deposit|जमा|डिपॉजिट|jama")
FEE = pattern("fee|fees|charge|शुल्क|फीस|shulk")
PLAN = pattern("plan|प्लान|योजना")


def parse(question, *, plans=(), currency=None, require_year=False):
    """Context defaults must come from the caller's page, never an inferred translation."""
    n = normalize(question)
    fields = dict.fromkeys(FIELDS)
    spans = {k: [] for k in FIELDS}
    issues = []

    def add(field, key, m):
        start, end = n.span(*m.span())
        spans[field].append(dict(value=key, start=start, end=end, text=question[start:end]))

    found = [(field, key, m) for field, key, pat in LEX for m in pat.finditer(n.text)]
    for field, key, m in sorted(found, key=lambda x: x[2].start()):
        if any(
            f == field and p.start() <= m.start() and p.end() >= m.end() and p.span() != m.span()
            for f, k, p in found
        ):
            continue
        add(field, key, m)
    for m in YEAR.finditer(n.text):
        start, end = m.groups()
        if end and (int(start) + 1) % (10 ** len(end)) != int(end):
            issues.append("invalid_year")
        add("year", start + ("-" + end[-2:] if end else ""), m)
    for k, values in spans.items():
        unique = {v["value"] for v in values}
        if len(unique) == 1:
            fields[k] = unique.pop()
        elif unique:
            issues.append("conflicting_" + k)
    defaults = {}
    for field, choices in (("column", plans), ("currency", [currency] if currency else [])):
        if not spans[field] and len(choices) == 1:
            fields[field] = defaults[field] = choices[0]
        if choices and fields[field] and fields[field] not in choices:
            issues.append("outside_context_" + field)
    for field in FIELDS:
        if field == "year" and not require_year:
            continue
        if not spans[field] and not fields[field]:
            issues.append("missing_" + field)
    if NEGATION.search(n.text):
        issues.append("negation")
    if ALTERNATIVE.search(n.text):
        issues.append("multiple_targets")
    if DEPOSIT.search(n.text) and FEE.search(n.text):
        issues.append("fee_or_deposit")
    if len(list(PLAN.finditer(n.text))) > len(spans["column"]):
        issues.append("unknown_plan")
    if re.search(r"[€£¥]", n.text):
        issues.append("unsupported_currency")
    if re.search(r"(?:plan|प्लान|योजना)\s+[a-f]\s*(?:/|or|या|ya)\s*[a-z]", n.text):
        issues.append("multiple_plans")
    return dict(
        version=VERSION,
        original=question,
        normalized=n.text,
        offsets=n.offsets,
        fields=fields,
        spans=spans,
        context=defaults,
        clarification_needed=bool(issues),
        issues=issues,
    )
