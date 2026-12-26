"""Synthetic, offline checks. No study inputs or inference needed."""

import subprocess
import sys
from types import SimpleNamespace

import pytest

from post_freeze.prompt_study import load, replay, report
from post_freeze.prompt_study.diagnose import Diagnostic, ideal_b1, paired, timing
from post_freeze.prompt_study.html_lookup import lookup
from post_freeze.candidate.verifier_v2 import Result
from rowsure.contracts import Request, Read

TABLE = (
    "<table><caption>Fees 2026</caption><tr><th>Item</th><th>A</th><th>B</th></tr>"
    "<tr><td>Rent</td><td>300</td><td>200</td></tr>"
    "<tr><td>Tax</td><td>30</td><td>20</td></tr></table>"
)


@pytest.fixture
def q():
    return Request(
        run_id="trial",
        page_id="page",
        page_hash="1" * 64,
        arm="F",
        request_id="one",
        mode="specific",
        adapter="campus_fee",
        programme="UG",
        row="Rent",
        column="B",
        table_title="Fees 2026",
        basis="semester",
        currency="INR",
        is_table_crop=False,
    )


def reading(q):
    return Read(
        arm="B1",
        run_id=q.run_id,
        request_id=q.request_id,
        page_hash=q.page_hash,
        origin="model",
        prompt_id="block_json",
        status="unclear",
        elapsed_seconds=1,
    )


def test_lookup(q):
    row, _ = lookup(TABLE, q)
    assert row["primary"] == "200"
    assert [c["raw"] for c in row["cells"]] == ["300", "200"]


@pytest.mark.parametrize(
    "bad",
    [
        TABLE[:-2],
        TABLE.replace("</th>", "", 1),
        TABLE.replace(">B<", "><"),
        TABLE.replace("<td>300", '<td colspan="2">300'),
        TABLE.replace("<tr>", "<tr><table>", 1),
        "<script>alert(1)</script>" + TABLE,
        TABLE.replace("<td>", '<td onclick="x">', 1),
        '<img src="file:example">' + TABLE,
        "\x60\x60\x60html\n" + TABLE,
        "<table></table>",
    ],
)
def test_reject_inert_or_broken(q, bad):
    with pytest.raises(ValueError):
        lookup(bad, q)


@pytest.mark.parametrize(
    "html,status",
    [
        (TABLE + TABLE, "ambiguous"),
        (TABLE.replace("Tax", "Rent"), "ambiguous"),
        (TABLE.replace(">A<", ">B<"), "ambiguous"),
        (TABLE.replace("200", ""), "unclear"),
        (TABLE.replace("Fees 2026", "Other"), "ambiguous"),
        (TABLE.replace("2026", "2025"), "ambiguous"),
        (TABLE.replace("Rent", "Rental"), "absent"),
    ],
)
def test_no_first_value(q, html, status):
    result, _ = lookup(html, q)
    assert result["status"] == status and result["primary"] is None


def test_merged(q):
    header = (
        '<tr><th rowspan="2">Item</th><th colspan="2">Plans</th></tr><tr><th>A</th><th>B</th></tr>'
    )
    html = TABLE.replace("<tr><th>Item</th><th>A</th><th>B</th></tr>", header)
    row, _ = lookup(html, q)
    assert row["cells"][1]["header_path"] == ["Plans", "B"] and row["primary"] == "200"
    assert lookup(html.replace(">A<", ">B<"), q)[0]["primary"] is None


def test_common(q):
    common = q.model_copy(update=dict(mode="common", column=None))
    assert lookup(TABLE, common)[0]["status"] == "conflict"
    assert replay.POLICY["allow_common"] is False


@pytest.mark.parametrize(
    "text",
    [
        "",
        "UG INR semester",
        "UG INR semester 2025",
        "PG INR semester 2026",
        "UG INR annual 2026",
        "UG semester 2026",
        "UG INR USD semester 2026",
        "UG INR semester 2025 and 2026",
    ],
)
def test_independent_evidence(q, text):
    assert not replay.independent(q, text)
    assert replay.independent(q, "UG INR semester 2026")


def test_missing_evidence_forces_review(monkeypatch, q):
    monkeypatch.setattr(
        replay,
        "decisions",
        lambda *args: {a: Result("ACCEPT", "BOUND", "200") for a in replay.ARMS},
    )
    b = reading(q).model_copy(update={"prompt_id": "block_html"})
    out = replay.evaluate(q, None, SimpleNamespace(raw_text="", tables=[]), None, None, b)
    assert all(
        out[a].status == "REVIEW" and out[a].reason == "NO_INDEPENDENT_SCOPE" for a in ("S", "B")
    )


@pytest.mark.parametrize("text", ["UG PG INR semester 2026", "UG INR per semester per year 2026"])
def test_conflicting_ocr(q, text):
    assert not replay.independent(q, text)


def test_programme_must_belong_to_unique_target(q):
    text = "UG Fees 2026 PG Fees 2026 INR per semester"
    target = SimpleNamespace(title_text="UG Fees 2026")
    other = SimpleNamespace(title_text="PG Fees 2026")
    assert replay.independent(q, text, [target])
    assert not replay.independent(q, text, [other])
    assert not replay.independent(q, text, [target, other])


def test_wrong_source(q):
    gold = dict(answerable=True, value="200", source_cell=["x/t1/r1/c2"])
    bad = replay.score(q, gold, {"S": Result("ACCEPT", "BOUND", "200", "page/t1/r1/c1")})["S"]
    assert bad["amount_ok"] and bad["wrong"] and not bad["source_ok"]


def test_injected_isolation(q):
    item = dict(
        row_values=["300", "200"], columns=["A", "B"], gold=dict(answerable=True, value="200")
    )
    d = ideal_b1(q, item)
    assert d.injected and d.read.origin == "injected" and d.read.primary == "200"
    with pytest.raises(ValueError):
        timing([d.read], False)
    with pytest.raises(ValueError):
        replay.adapt(q, d.read)
    with pytest.raises(ValueError):
        Diagnostic(reading(q))
    with pytest.raises(ValueError):
        load.index_reads([d.read], {"one": (q, None)}, "ideal_b1")
    item.update(row_values=None, gold=dict(answerable=False, value=None))
    assert ideal_b1(q, item).read.status == "absent"


def test_ids(q):
    r = reading(q)
    tasks = {"one": (q, None)}
    assert load.index_reads([r], tasks, "block_json") == {"one": r}
    for records in [
        [],
        [r, r],
        *[
            [r.model_copy(update=change)]
            for change in (
                dict(request_id="other"),
                dict(run_id="other"),
                dict(page_hash="2" * 64),
                dict(origin="injected"),
                dict(prompt_id="block_html"),
                dict(arm="B0"),
                dict(elapsed_seconds=None),
            )
        ],
    ]:
        with pytest.raises(ValueError):
            load.index_reads(records, tasks, "block_json")
    with pytest.raises(ValueError):
        load.parse(b'{"a":1,"a":2}')


@pytest.mark.parametrize(
    "field", ["revision", "model_hash", "precision", "commit", "devices", "tasks_sha256"]
)
def test_run_provenance(field):
    settings = {**load.SETTINGS, field: "tampered"}
    run = dict(requests=72, variants=load.PROMPTS, settings=settings)
    with pytest.raises(ValueError, match="settings"):
        load.validate_run(run, load.WORKER, b"")
    with pytest.raises(ValueError, match="worker"):
        load.validate_run(run, "other", b"")


def test_bad_witness(q):
    w = SimpleNamespace(
        page_hash=q.page_hash,
        run_id=q.run_id,
        arm="F",
        status="read",
        engine="tesserocr",
        engine_version="2.13.0",
        model_sha256=load.OCR,
        words=[1],
        fault=None,
    )
    load.validate_witness(q, w)
    for k, v in [("model_sha256", "bad"), ("words", []), ("status", "empty"), ("page_hash", "bad")]:
        with pytest.raises(ValueError):
            load.validate_witness(q, SimpleNamespace(**{**vars(w), k: v}))


def test_wrong_pack(tmp_path):
    p = tmp_path / "invalid"
    p.write_bytes(b"not a pack")
    for name in load.PINS:
        with pytest.raises(ValueError):
            load.pinned(p, name)


def test_paired():
    a = dict(correct=True, wrong=False)
    b = dict(correct=False, wrong=True)
    p = paired({"i": a, "j": b}, {"i": b, "j": a})
    assert p == dict(gained=1, lost=1, new_errors=1, prevented_errors=1, both_correct=0)
    with pytest.raises(ValueError):
        paired({"i": a}, {"j": b})


def test_cli():
    result = subprocess.run(
        [sys.executable, "-B", report.__file__, "--help"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert all(a in result.stdout for a in ("--pack", "--results", "--key"))
