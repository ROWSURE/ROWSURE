import json
from pathlib import Path
import pytest
import numpy as np
from PIL import Image
from rowsure.fakes import load_case, load_request_page
from rowsure.contracts import Witness, Read, Fault, Box, Word, Evidence
from rowsure.policy import decide
from rowsure.reader import parse_structured
from rowsure.reconcile import build
from rowsure.arms import replay, run
from rowsure.locate import detect
from rowsure.adapters import kind
from rowsure.degrade import apply, EFFECTS
from rowsure.metrics import metrics, gate
from rowsure.runner import batch, digest


def case(name="specific"):
    q, p = load_request_page(name)
    data = load_case(name)
    w = Witness.model_validate(data["witness"])
    w.raw_text = "UG INR semester"
    r = Read.model_validate(data["read"])
    r.arm = "B1"
    return q, p, {"B1": r, "B0": r.model_copy(update={"arm": "B0"})}, w


@pytest.mark.parametrize(
    "raw", ["", " ", "{}", "null", '{"status":"ok","status":"ok"}', '{"status":"ok"']
)
def test_broken(raw):
    with pytest.raises(ValueError):
        parse_structured(raw)


def test_schema():
    data = dict(
        status="ok",
        title="UG",
        row="rent",
        column="B",
        basis="semester",
        currency="INR",
        cells=[dict(column="B", raw="100", note=None)],
        primary="100",
    )
    assert parse_structured(json.dumps(data))[0]["primary"] == "100"
    for extra in [
        dict(x=None),
        dict(cells={}),
        dict(cells=[]),
        dict(cells=[{"raw": "1"}]),
        dict(primary=100),
        dict(primary=" "),
        dict(status="absent"),
    ]:
        with pytest.raises(ValueError):
            parse_structured(json.dumps(data | extra))
    with pytest.raises(ValueError):
        parse_structured(json.dumps(data), hit_cap=True)
    with pytest.raises(ValueError):
        parse_structured(json.dumps(data).replace('"raw":', '"raw":"1","raw":'))


def test_distinct():
    assert [kind(v) for v in ["Nil", "–", "", "0", "00", "₹1,20,000/-"]] == [
        "nil",
        "dash",
        "blank",
        "zero",
        "unreadable",
        "amount",
    ]


@pytest.mark.parametrize("name", ["common", "specific", "row", "question"])
def test_known_tasks(name):
    q, p, r, w = case(name)
    assert run(q, p, r, w, "F").status == "ACCEPT"
    assert Evidence.model_validate_json(build(q, p, [r["B1"]], w, q.adapter).model_dump_json())


@pytest.mark.parametrize(
    "scenario",
    [
        "wrong_cell",
        "wrong_year",
        "missing_column",
        "glare",
        "conflicting_duplicate",
        "unknown_document",
        "ambiguous_borderless",
        "attack",
        "cap",
        "edge",
        "note",
        "path",
        "header_order",
        "blank",
        "overlap",
        "duplicate_heading",
    ],
)
def test_hold(scenario):
    q, p, r, w = case()
    b = r["B1"]
    if scenario == "wrong_cell":
        w.cells[1].raw = "75,500"
    if scenario == "wrong_year":
        b.basis = "year"
    if scenario == "missing_column":
        q.column = None
    if scenario == "glare":
        w.cells[1].raw = None
    if scenario == "conflicting_duplicate":
        w.tables.append(w.tables[0].model_copy())
    if scenario == "unknown_document":
        w.raw_text = "Invoice only"
    if scenario == "ambiguous_borderless":
        w.tables[0].n_cols_rules = None
    if scenario == "attack":
        b.primary = "99999"
    if scenario == "cap":
        b.hit_cap = True
    if scenario == "edge":
        w.tables[0].flags = ["EDGE"]
    if scenario == "note":
        b.cells[1].note = "conditions apply"
    if scenario == "path":
        b.cells[1].header_path = ["Other", "Plan B"]
    if scenario == "header_order":
        b.cells.reverse()
    if scenario == "blank":
        b.cells.pop()
    if scenario == "overlap":
        w.cells[1].bbox = w.cells[0].bbox
    if scenario == "duplicate_heading":
        w.cells[1].col = w.cells[0].col
    result = run(q, p, r, w, "F")
    assert result.status == "REVIEW" and result.value is None
    if scenario == "missing_column":
        assert result.reasons == ["NEED_COLUMN"]


def test_absence():
    q, p, r, w = case()
    q.row = "Late fee"
    b = r["B1"]
    b.row = q.row
    b.status = "absent"
    b.primary = None
    b.cells = []
    assert run(q, p, r, w, "F").status == "ABSTAIN"
    w.tables[0].flags = ["OPEN_SIDE"]
    assert run(q, p, r, w, "F").status == "REVIEW"


def test_common_ablation_and_known_misses():
    q, p, r, w = case("common")
    a = replay(q, p, r, w)
    assert {k for k in ("S", "U", "I", "F", "G") if a[k].value} == {"S", "F", "G"}
    # If an unseen third column fools both paths, the observed two still pass.
    assert a["F"].status == "ACCEPT"
    w.tables[0].n_cols_rules = 3
    b = replay(q, p, r, w)
    assert b["F"].value is None and b["G"].value
    w.tables[0].n_cols_rules = 2
    for c in w.cells + r["B1"].cells:
        c.raw = "17000"
    r["B1"].primary = "17000"
    assert run(q, p, r, w, "F").value == "17000"  # Both misread the same number.


def test_bilingual_literal():
    q, p, r, w = case()
    q.column = "Plan B योजना"
    c = w.cells[1]
    b = r["B1"]
    b.column = c.col = b.cells[1].column = q.column
    c.header_path = b.cells[1].header_path = [q.column]
    assert run(q, p, r, w, "F").status == "ACCEPT"


def test_isolation():
    q, p, r, w = case()
    original = replay(q, p, r, w)
    for fault in (
        {"bad": "json"},
        None,
        r["B1"].model_copy(update=dict(status="fault", fault=Fault(code="TIMEOUT"))),
    ):
        got = replay(q, p, r | {"B1": fault}, w)
        assert got["O"] == original["O"] and got["B0"] == original["B0"]
        assert got["F"].value is None
    w.fault = Fault(code="TIMEOUT")
    assert replay(q, p, r, w)["B1"] == original["B1"]


def test_world_limits():
    e = Evidence.model_validate(load_case("common")["evidence"])
    for worlds in [e.worlds * 33, [e.worlds[0][:1], e.worlds[0][1:]], [[e.slots[0].address] * 2]]:
        assert decide(e.model_copy(update={"worlds": worlds}), {}).value is None


def word(x, y, t):
    return Word(raw_text=t, bbox=Box(x0=x, x1=x + 24, y0=y, y1=y + 10))


@pytest.mark.parametrize(
    "trap", ["plain", "merged", "duplicate", "overlap", "edge", "extra", "footnote", "blank"]
)
def test_geometry(trap):
    a = np.full((200, 360), 255, np.uint8)
    for x in (20, 120, 220, 320):
        a[20:171, x] = 0
    for y in (20, 70, 120, 170):
        a[y, 20:321] = 0
    words = [
        word(40 + i * 100, 35 + j * 50, t)
        for j, row in enumerate([["Fee", "A", "B"], ["Rent", "10", "20"], ["Tax", "5", "6"]])
        for i, t in enumerate(row)
    ]
    if trap == "merged":
        a[21:70, 220] = 255
    if trap == "duplicate":
        words[2].raw_text = "A"
    if trap == "overlap":
        words.append(word(142, 85, "1"))
    if trap == "edge":
        a = a[:, :322]
    if trap == "extra":
        words.append(word(330, 80, "123"))
    if trap == "footnote":
        words.append(word(50, 180, "*"))
    if trap == "blank":
        words.pop(4)
        a[85:93, 145:150] = 0
    tables, cells = detect(a, words)
    assert len(tables) == 1 and len(cells) == 4
    if trap in ("overlap", "extra", "blank"):
        expected = "PATH_NOT_UNIQUE" if trap == "overlap" else "INK_OUTSIDE"
        assert expected in cells[0].flags
        assert not cells[-1].flags
    else:
        assert bool(tables[0].flags) == (trap not in ("plain", "footnote"))
    if trap == "blank":
        assert cells[0].raw is None


def test_borderless_and_empty():
    words = [
        word(40 + i * 100, 35 + j * 50, t)
        for j, row in enumerate([["Fee", "A", "B"], ["Rent", "10", "20"], ["Tax", "5", "6"]])
        for i, t in enumerate(row)
    ]
    tables, cells = detect(np.full((200, 360), 255, np.uint8), words)
    assert tables[0].n_cols_rules is None and tables[0].n_cols_gutters == 2 and len(cells) == 4


def test_perturbations():
    im = Image.open("fixtures/common.png").convert("RGB")
    for label in EFFECTS:
        assert len({apply(im, label, i).tobytes() for i in [1, 2, 3]}) == 3


def test_metrics():
    items = [
        dict(
            id=str(i),
            status="ACCEPT" if i < 8 else "REVIEW" if i < 10 else "ABSTAIN",
            answerable=i != 7,
            correct=i < 6,
            source_ok=i < 5,
            seconds=2,
        )
        for i in range(12)
    ]
    m = metrics(items)
    assert m["accepted_accuracy"] == 0.75 and m["selective_risk"] == 0.25 and m["seconds"] == 24
    assert m["correct_yield"] + m["silent_errors"] == m["coverage"] == 8 / 12
    assert (
        m["false_abstention"] == 2 / 11
        and m["wrong_on_unanswerable"] == 1
        and m["source_accuracy"] == 5 / 8
    )
    assert metrics(items[-2:])["accepted_accuracy"] is None
    assert gate([])["inventory"] == "inconclusive"


def test_restart(tmp_path):
    prompt = tmp_path / "prompts"
    prompt.mkdir()
    for name in ("direct", "block_json"):
        (prompt / f"{name}.txt").write_text("original")
    (tmp_path / "pages").mkdir()
    data = Path("fixtures/specific.png").read_bytes()
    page = tmp_path / "pages/demo.png"
    page.write_bytes(data)

    def manifest():
        (tmp_path / "manifest.json").write_text(
            json.dumps(
                [
                    dict(
                        id="demo",
                        page_hash=digest(page.read_bytes()),
                        row="Rent",
                        column="Plan B",
                        table_title="UG",
                    )
                ]
            )
        )

    manifest()

    class Reader:
        cap = 10
        block = "block_json"
        prompt_dir = prompt
        calls = []

        def read(self, p, q, a):
            if len(self.calls) == 1 and a == "B1" and not hasattr(self, "stopped"):
                self.stopped = True
                raise KeyboardInterrupt
            self.calls.append(a)
            return Read(
                arm=a,
                request_id=q.request_id,
                run_id=q.run_id,
                page_hash=q.page_hash,
                status="unclear",
                prompt_id="direct" if a == "B0" else self.block,
                origin="injected",
            )

    reader = Reader()
    with pytest.raises(KeyboardInterrupt):
        batch(reader, tmp_path, tmp_path, {})
    assert batch(reader, tmp_path, tmp_path, {}) == 2 and reader.calls == ["B0", "B1"]
    batch(reader, tmp_path, tmp_path, {})
    assert len(reader.calls) == 2
    (prompt / "direct.txt").write_text("changed")
    batch(reader, tmp_path, tmp_path, {})
    assert reader.calls == ["B0", "B1", "B0"]
    Image.new("RGB", (30, 30)).save(page)
    manifest()
    batch(reader, tmp_path, tmp_path, {})
    assert len(reader.calls) == 5


def test_absence_needs_a_real_column():
    q, p, r, w = case()
    q.row = "Late fee"
    q.column = "Missing plan"
    b = r["B1"]
    b.row = q.row
    b.status = "absent"
    b.primary = None
    b.cells = []
    assert run(q, p, r, w, "F").status == "REVIEW"


def test_common_ocr_control_is_independent():
    q, p, _, w = case("common")
    result = run(q, p, {}, w, "O")
    assert result.status == "ACCEPT" and len(result.sources) >= 2
    for bad in (None, "99,999"):
        changed = w.model_copy(deep=True)
        changed.cells[-1].raw = bad
        assert run(q, p, {}, changed, "O").status == "REVIEW"
    w.tables[0].flags = ["NOTE"]
    assert run(q, p, {}, w, "O").status == "REVIEW"


def test_direct_common_requests_a_single_answer(monkeypatch):
    from rowsure import reader

    q, p, _, _ = case("common")
    prompts = []

    def ask(processor, model, image, prompt, cap):
        prompts.append(prompt)
        return dict(
            raw_text="12,000",
            hit_cap=False,
            n_in_tokens=10,
            n_out_tokens=4,
            elapsed_seconds=1.0,
            token_scores=[],
            fault=None,
        )

    monkeypatch.setattr(reader, "ask", ask)
    r = reader.PatramReader(None, None).read(p, q, "B0")
    assert r.primary == "12,000" and len(prompts) == 1
    assert q.row in prompts[0] and "single" in prompts[0] and "period" in prompts[0]
