"""Paired question-only development evaluation. One split for all translations."""

import json
import csv
import hashlib
from pathlib import Path

from .question_parser import parse, VERSION

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "release/post_freeze/multilingual"
LANG = ("English", "Hindi", "Hinglish")
# Explicit canonical labels, independent of the lexicon and span extraction.
CASES = [
    (
        "sample",
        "UG|Residence charge|Plan C|semester|INR|",
        False,
        "What is the UG residence charge per semester for Plan C?",
        "प्लान C में स्नातक छात्रों के लिए प्रति सेमेस्टर आवास शुल्क कितना है?",
        "Plan C mein UG ka residence charge har semester kitna hai?",
    ),
    (
        "missing row",
        "UG|Library fee|Plan A|semester|INR|",
        False,
        "Plan A, undergraduate library fee each semester?",
        "योजना ए में स्नातक का प्रति सेमेस्टर पुस्तकालय शुल्क?",
        "UG ki library shulk har sem Plan A mein kitni hai?",
    ),
    (
        "similar rent",
        "UG|Seat rent|Plan B|semester|INR|",
        False,
        "Seat rent for UG students on Plan B per semester?",
        "स्नातक का सीट किराया प्लान बी में प्रति सत्र बताइए।",
        "Plan B pe UG ka seat ka kiraya har semester batao",
    ),
    (
        "similar rental",
        "UG|Seat rental|Plan B|semester|INR|",
        False,
        "Per semester, what is seat rental for UG Plan B?",
        "प्लान बी स्नातक सीट रेंटल प्रति सेमेस्टर?",
        "UG Plan B ka seat rental per sem kya hai?",
    ),
    (
        "similar rental fee",
        "PG|Seat rental fee|Plan B|year|INR|",
        False,
        "PG annual seat rental fee on Plan B?",
        "स्नातकोत्तर योजना बी का वार्षिक सीट रेंटल शुल्क?",
        "PG ka seat rental fee Plan B pe har saal?",
    ),
    (
        "fee",
        "PG|Hostel fee|Plan A|year|INR|",
        False,
        "Hostel fees per year for postgraduate Plan A?",
        "हर साल पीजी के लिए प्लान ए में छात्रावास शुल्क?",
        "PG ka hostel ki fees Plan A pe saalana?",
    ),
    (
        "deposit",
        "PG|Hostel deposit|Plan A|year|INR|",
        False,
        "Plan A PG hostel deposit per year?",
        "पीजी प्लान ए की वार्षिक छात्रावास जमा राशि?",
        "Plan A PG ka hostel jama rashi har saal?",
    ),
    (
        "missing plan",
        "UG|Tuition fee||semester|INR|",
        True,
        "What is the UG tuition fee per semester?",
        "स्नातक का शिक्षण शुल्क प्रति सेमेस्टर क्या है?",
        "UG ki tuition ki fees per sem kitni?",
    ),
    (
        "missing programme",
        "|Mess advance|Plan C|semester|INR|",
        True,
        "Plan C mess advance per semester?",
        "योजना सी का मेस अग्रिम हर सत्र?",
        "Mess advance har semester Plan C ka batao",
    ),
    (
        "missing period",
        "UG|Hostel fee|Plan A||INR|",
        True,
        "UG Plan A hostel fee?",
        "यूजी प्लान ए हॉस्टल फीस?",
        "UG Plan A ka hostel shulk?",
    ),
    (
        "unknown row",
        "UG||Plan C|semester|INR|",
        True,
        "UG Plan C garden levy per semester?",
        "स्नातक प्लान सी उद्यान उपकर प्रति सेमेस्टर?",
        "UG Plan C mein garden levy har sem?",
    ),
    (
        "period conflict",
        "UG|Residence charge|Plan C||INR|",
        True,
        "UG Plan C residence charge per year or semester?",
        "यूजी प्लान सी आवास शुल्क वार्षिक या प्रति सेमेस्टर?",
        "UG Plan C ka awas shulk har saal ya har sem?",
    ),
    (
        "year conflict",
        "PG|Mess advance|Plan B|semester|INR|",
        True,
        "PG Plan B mess advance per semester for 2025-26 or 2026-27?",
        "पीजी प्लान बी भोजन अग्रिम प्रति सत्र २०२५-२६ या २०२६-२७?",
        "PG Plan B ka mess agrim har sem 2025-26 ya 2026-27?",
    ),
    (
        "year",
        "B.Tech|Tuition fee|Plan B|year|INR|2026-27",
        False,
        "B.Tech Plan B annual tuition fee in 2026–27 (INR)?",
        "बीटेक योजना बी शिक्षण शुल्क प्रति वर्ष २०२६–२७ रुपये में?",
        "BTech Plan B 2026-27 tuition fees har saal rupaye mein?",
    ),
    (
        "negation",
        "UG|Seat rent|Plan C|semester|INR|",
        True,
        "Not seat rent for UG Plan C per semester.",
        "स्नातक प्लान सी प्रति सत्र सीट किराया नहीं।",
        "UG ka seat rent nahi Plan C per sem",
    ),
    (
        "plans conflict",
        "UG|Hostel fee||semester|INR|",
        True,
        "UG hostel fee each semester Plan A or Plan C?",
        "स्नातक छात्रावास शुल्क प्रति सत्र योजना ए या योजना सी?",
        "UG hostel fees har sem Plan A ya Plan C?",
    ),
    (
        "programme conflict",
        "|Hostel fee|Plan B|year|INR|",
        True,
        "UG or PG Plan B annual hostel fee?",
        "यूजी या पीजी योजना बी वार्षिक छात्रावास शुल्क?",
        "UG ya PG Plan B hostel fees salana?",
    ),
    (
        "currency conflict",
        "UG|Security deposit|Plan A|semester||",
        True,
        "UG Plan A security deposit per semester in ₹ or $?",
        "स्नातक योजना ए सुरक्षा जमा प्रति सत्र ₹ या $?",
        "UG Plan A ki suraksha jama har semester ₹ ya $?",
    ),
    (
        "missing row on sample",
        "UG|Internet fee|Plan C|semester|INR|",
        False,
        "How much is the internet fee per semester for UG Plan C?",
        "योजना सी स्नातक का इंटरनेट शुल्क प्रति सेमेस्टर?",
        "Plan C mein snatak ka internet shulk har sem?",
    ),
    (
        "monthly",
        "M.Tech|Residence charge|Plan C|month|INR|2025-26",
        False,
        "2025-26 Plan C monthly M.Tech residence charge?",
        "२०२५-२६ में एमटेक प्लान सी का मासिक आवास शुल्क?",
        "MTech Plan C 2025-26 ka aavaas shulk har mahine?",
    ),
]


def evaluate():
    rows = []
    for idx, (label, canonical, clarify, *questions) in enumerate(CASES, 1):
        gold = dict(
            zip(
                ("programme", "fee_row", "column", "period", "currency", "year"),
                (v or None for v in canonical.split("|")),
                strict=True,
            )
        )
        for lang, q in zip(LANG, questions, strict=True):
            result = parse(q, plans=["Plan A", "Plan B", "Plan C"], currency="INR")
            errors = [k for k, v in gold.items() if result["fields"][k] != v]
            rows.append(
                dict(
                    group=idx,
                    case=label,
                    language=lang,
                    question=q,
                    expected=gold,
                    expected_clarification=clarify,
                    parsed=result["fields"],
                    clarification_needed=result["clarification_needed"],
                    context=result["context"],
                    issues=result["issues"],
                    spans=result["spans"],
                    mismatches=errors,
                    clarification_ok=result["clarification_needed"] == clarify,
                )
            )
    return rows


def sample_check(rows, sample):
    """Join by filename and canonical fields. Do not issue new reader calls."""
    path = ROOT / sample
    tasks = json.loads((path.parents[1] / "tasks.json").read_bytes())
    (request,) = [x["request"] for x in tasks if Path(x["page"]["image_path"]).name == path.name]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == request["page_hash"]
    fields = dict(
        programme=request["programme"],
        fee_row=request["row"],
        column=request["column"],
        period=request["basis"],
        currency=request["currency"],
        year=None,
    )
    with (ROOT / "release/phase4/traces.csv").open(encoding="utf8", newline="") as stream:
        (trace,) = [
            r
            for r in csv.DictReader(stream)
            if r["id"] == request["request_id"] and r["arm"] == "S"
        ]
    languages = [
        r["language"]
        for r in rows
        if r["case"] == "sample" and r["parsed"] == fields and not r["clarification_needed"]
    ]
    return dict(
        matched_languages=languages,
        saved_decision=trace["status"],
        source=trace["sources"],
        value=trace["value"],
        independent_image_reads=1,
        new_model_calls=0,
    )


def main():
    rows = evaluate()
    report = dict(
        version=VERSION,
        groups=len(CASES),
        phrasings=len(rows),
        split="development",
        scope="Question parsing only. INR from page context. A named missing row remains a lookup.",
        sample="release/replay/phase4/pages/eval-1-1-clean.png",
        languages={},
    )
    report["shared_saved_example"] = sample_check(rows, report["sample"])
    for lang in LANG:
        local = [r for r in rows if r["language"] == lang]
        exact = sum(not r["mismatches"] for r in local)
        correct = sum(r["clarification_ok"] for r in local)
        required = [r for r in local if r["expected_clarification"]]
        report["languages"][lang] = dict(
            n=len(local),
            exact=exact,
            field_match_rate=exact / len(local),
            clarification_correct=correct,
            clarification_accuracy=correct / len(local),
            required=len(required),
            caught=sum(r["clarification_ok"] for r in required),
            errors=[r["group"] for r in local if r["mismatches"] or not r["clarification_ok"]],
        )
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in [("summary", report), ("cases", rows)]:
        (OUT / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
    print(report)


if __name__ == "__main__":
    main()
