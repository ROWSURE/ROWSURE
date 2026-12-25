"""Integration tests for v3.1: saved Patram reads + real reconciler + policy + I4."""
from pathlib import Path

import pytest

from rowsure import arms
from rowsure.contracts import Gold, Page, Read, Request, Witness, Word
from rowsure.fakes import load_case, load_request_page
from rowsure.locate import locate
from rowsure.metrics import i4_ablation
from rowsure.pipeline import ingest_and_run, saved_pipeline

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
ALL_FIXTURES = ("common", "specific", "row", "question", "fault", "absent", "need_column", "nit_b5")


class _LocateFixtureWitness:
    def __init__(self, case):
        self.words = [Word.model_validate(w) for w in case["witness"]["words"]]
        self.raw_text = case["witness"].get("raw_text") or " ".join(w.raw_text for w in self.words)

    def extract(self, page, lang="en"):
        base = Witness(
            run_id=page.run_id,
            page_hash=page.page_hash,
            arm=page.arm,
            engine="tesserocr",
            engine_version="fixture-words",
            box_level="word",
            status="read" if self.words else "empty",
            words=self.words,
            raw_text=self.raw_text,
        )
        return locate(page, base)


def _reconcilable_fixture(name):
    """Return (request, page, read, witness, gold) with witness.raw_text and read scope populated."""
    case = load_case(name)
    q = Request.model_validate(case["request"])
    p = Page.model_validate(case["page"])
    r = Read.model_validate(case["read"])
    w = Witness.model_validate(case["witness"])
    g = Gold.model_validate(case["gold"])
    if not w.raw_text:
        words_text = " ".join(word.raw_text for word in w.words)
        scope = " ".join(x for x in (q.programme, q.basis, q.currency) if x)
        w = w.model_copy(update={"raw_text": f"{scope} {words_text}".strip()})
    if q.currency and not r.currency:
        r = r.model_copy(update={"currency": q.currency})
    if q.basis and not r.basis:
        r = r.model_copy(update={"basis": q.basis})
    if not r.title and w.tables:
        r = r.model_copy(update={"title": w.tables[0].title_text})
    return q, p, r, w, g


@pytest.mark.parametrize("name", ALL_FIXTURES)
@pytest.mark.parametrize("arm", ("S", "U", "I", "F", "G"))
def test_v3_1_pipeline_matches_arms_run_on_fixtures(name, arm):
    case = load_case(name)
    request, page = load_request_page(name)
    q = request.model_copy(update={"arm": arm})
    p = page.model_copy(update={"arm": arm})
    r_pipe = Read.model_validate(case["read"]).model_copy(update={"arm": arm})
    r_arms = r_pipe.model_copy(update={"arm": "B1"})
    w = Witness.model_validate(case["witness"]).model_copy(update={"arm": arm})

    pipe = saved_pipeline([r_pipe], type("_W", (), {"extract": lambda self, pg, lang="en": w})())

    got = pipe.run(q, p, arm)
    expected = arms.run(q, p, {"B1": r_arms}, w, arm, {"allow_common": True})
    if name == "fault":
        assert got.status == expected.status == "REVIEW"
        assert got.value is None and expected.value is None
    else:
        assert got == expected


def test_v3_1_all_eight_arms_replay():
    for name in ("common", "specific"):
        case = load_case(name)
        request, page = load_request_page(name)
        raw_read = Read.model_validate(case["read"])
        raw_witness = Witness.model_validate(case["witness"])
        for arm in arms.ARMS:
            q = request.model_copy(update={"arm": arm})
            p = page.model_copy(update={"arm": arm})
            origin = "B0" if arm == "B0" else "B1"
            r = raw_read.model_copy(update={"arm": origin})
            w = raw_witness.model_copy(update={"arm": arm})
            decision = arms.run(q, p, {origin: r}, w, arm, {"allow_common": True})
            assert decision.arm == arm
            assert decision.status in ("ACCEPT", "REVIEW", "ABSTAIN")


def test_v3_1_real_ingest_locate_and_reconcile_accept(tmp_path):
    from PIL import Image, ImageDraw
    from rowsure.ingest import render

    # Draw a clean ruled 2-column fee table PNG with 2 data rows (so gutters() sees >=3 lines)
    img = Image.new("RGB", (600, 260), "white")
    draw = ImageDraw.Draw(img)
    # Outer box & grid: col0 [20..200], col1 [200..380], col2 [380..560]; header [60..110], row1 [110..160], row2 [160..210]
    draw.rectangle([20, 60, 560, 210], outline="black", width=2)
    draw.line([200, 60, 200, 210], fill="black", width=2)
    draw.line([380, 60, 380, 210], fill="black", width=2)
    draw.line([20, 110, 560, 110], fill="black", width=2)
    draw.line([20, 160, 560, 160], fill="black", width=2)
    png_path = tmp_path / "clean_table.png"
    img.save(png_path)

    words = [
        Word(bbox={"x0": 40, "y0": 20, "x1": 220, "y1": 40}, raw_text="BTech Tuition Fee"),
        Word(bbox={"x0": 40, "y0": 75, "x1": 120, "y1": 95}, raw_text="Item"),
        Word(bbox={"x0": 230, "y0": 75, "x1": 310, "y1": 95}, raw_text="Plan A"),
        Word(bbox={"x0": 410, "y0": 75, "x1": 490, "y1": 95}, raw_text="Plan B"),
        Word(bbox={"x0": 40, "y0": 125, "x1": 120, "y1": 145}, raw_text="Hostel"),
        Word(bbox={"x0": 230, "y0": 125, "x1": 300, "y1": 145}, raw_text="12000"),
        Word(bbox={"x0": 410, "y0": 125, "x1": 480, "y1": 145}, raw_text="12000"),
        Word(bbox={"x0": 40, "y0": 175, "x1": 120, "y1": 195}, raw_text="Mess"),
        Word(bbox={"x0": 230, "y0": 175, "x1": 300, "y1": 195}, raw_text="5000"),
        Word(bbox={"x0": 410, "y0": 175, "x1": 480, "y1": 195}, raw_text="5000"),
    ]
    q, _, r, _, g = _reconcilable_fixture("common")
    q_clean = q.model_copy(
        update={
            "programme": "BTech",
            "row": "Hostel",
            "table_title": "BTech Tuition Fee",
        }
    )
    r_clean = r.model_copy(
        update={
            "title": "BTech Tuition Fee",
            "row": "Hostel",
            "primary": "12000",
            "cells": [
                r.cells[0].model_copy(update={"column": "Plan A", "raw": "12000", "header_path": ["Plan A"]}),
                r.cells[1].model_copy(update={"column": "Plan B", "raw": "12000", "header_path": ["Plan B"]}),
            ],
        }
    )
    raw_text = "BTech Tuition Fee semester INR Hostel Plan A Plan B 12000"

    class _CleanWitness:
        def extract(self, page, lang="en"):
            base = Witness(
                run_id=page.run_id,
                page_hash=page.page_hash,
                arm=page.arm,
                engine="tesserocr",
                engine_version="test",
                box_level="word",
                status="read",
                words=words,
                raw_text=raw_text,
            )
            return locate(page, base)

    rendered = render(png_path.read_bytes(), 0, output_dir=tmp_path)
    assert rendered.page_hash
    pipe = saved_pipeline([r_clean], _CleanWitness(), align_provenance=True)
    decision = ingest_and_run(
        png_path.read_bytes(),
        0,
        q_clean,
        pipe,
        q_clean.arm,
        output_dir=tmp_path,
    )
    assert decision.status == "ACCEPT"
    assert decision.value == "12000"


def test_v3_1_reconcile_rejects_value_conflict_and_header_mismatch():
    q, p, r, w, _ = _reconcilable_fixture("specific")
    witness_adapter = type("_W", (), {"extract": lambda self, pg, lang="en": w})()

    # Value conflict
    bad_val_read = r.model_copy(deep=True)
    for cell in bad_val_read.cells:
        cell.raw = "99999"
    bad_val_read.primary = "99999"
    dec_val = saved_pipeline([bad_val_read], witness_adapter).run(q, p, q.arm)
    assert dec_val.status == "REVIEW"
    assert dec_val.value is None
    assert dec_val.reasons == ["VALUE_CONFLICT"]

    # Header mismatch
    bad_col_read = r.model_copy(deep=True)
    for cell in bad_col_read.cells:
        cell.column = "Wrong Plan"
    dec_col = saved_pipeline([bad_col_read], witness_adapter).run(q, p, q.arm)
    assert dec_col.status == "REVIEW"
    assert dec_col.value is None
    assert dec_col.reasons == ["HEADER_PATH"]


def test_v3_1_i4_ablation_requires_both_address_and_digits():
    q, p, r, w, g = _reconcilable_fixture("specific")

    # Item 2: address matches, but Patram misread digits
    bad_digits_r = r.model_copy(deep=True)
    for cell in bad_digits_r.cells:
        cell.raw = "99999"
    bad_digits_r.primary = "99999"

    # Item 3: digits match another cell on page, but wrong column/header
    wrong_col_r = r.model_copy(deep=True)
    for cell in wrong_col_r.cells:
        cell.column = "Wrong Plan"

    counts = i4_ablation(
        [
            (q, p, r, w, g),
            (q, p, bad_digits_r, w, g),
            (q, p, wrong_col_r, w, g),
        ]
    )
    assert counts["address_only"]["wrong"] == 1
    assert counts["digits_only"]["wrong"] == 2
    assert counts["both"]["wrong"] == 0
    assert counts["both"]["correct"] == 1
