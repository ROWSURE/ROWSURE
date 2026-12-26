from .eval_multilingual import evaluate
from .question_parser import normalize, parse


def test_reversible_and_distinct():
    raw = "  सीट\tकिराया  ₹१२.५०*  नहीं  २०२५–२६ "
    n = normalize(raw)
    assert "₹12.50* नहीं 2025–26" in n.text
    assert n.original == raw
    assert "".join(raw[a:b] for a, b in dict.fromkeys(n.offsets)) == raw
    result = parse(raw)
    assert result["clarification_needed"] and "negation" in result["issues"]
    for spans in result["spans"].values():
        for s in spans:
            assert raw[s["start"] : s["end"]] == s["text"]


def test_closed_vocabulary():
    assert parse("seat rental fee")["fields"]["fee_row"] == "Seat rental fee"
    assert parse("seat rental")["fields"]["fee_row"] == "Seat rental"
    assert parse("seat rent")["fields"]["fee_row"] == "Seat rent"
    assert parse("UG seat rennt Plan A INR semester")["clarification_needed"]
    assert parse("UG seat rent INR semester", plans=["Plan B", "Plan C"])["clarification_needed"]
    assert parse("UG seat rent INR semester", plans=["Plan C"])["context"] == {"column": "Plan C"}
    assert parse("UG seat rent INR semester Plan C", require_year=True)["clarification_needed"]


def test_paired_groups():
    data = evaluate()
    assert len(data) == 60 and len({x["group"] for x in data}) == 20
    assert all(not x["mismatches"] and x["clarification_ok"] for x in data)
