"""Integration tests for v3.0: real ingest + real witness/locate + fake reader."""
from pathlib import Path

import pytest

from rowsure.contracts import Fault, Witness, Word
from rowsure.fakes import AlignedFakeReader, AlignedFakeReconciler, load_case, load_request_page
from rowsure.ingest import render
from rowsure.locate import RealWitness, extract_boxes, locate
from rowsure.pipeline import Pipeline, ingest_and_run

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
TESSDATA_ENG = Path(__file__).resolve().parents[2] / "private" / "tessdata" / "eng.traineddata"


class _LocateWithFixtureWordsWitness:
    """Test witness that runs real locate.locate() using fixture OCR words."""

    def __init__(self, case):
        self.words = [Word.model_validate(w) for w in case["witness"]["words"]]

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
        )
        return locate(page, base)


def test_v3_0_ingest_fault_routes_to_review(tmp_path):
    request, _ = load_request_page("common")
    pipeline = Pipeline(
        AlignedFakeReader(load_case("common")),
        _LocateWithFixtureWordsWitness(load_case("common")),
        AlignedFakeReconciler(load_case("common")),
        {"allow_common": True},
    )

    bad_type = ingest_and_run(b"not a pdf", 0, request, pipeline, request.arm, output_dir=tmp_path)
    assert bad_type.status == "REVIEW"
    assert bad_type.value is None
    assert bad_type.reasons == ["WRONG_TYPE"]

    bad_index = ingest_and_run(
        (FIXTURES / "common.png").read_bytes(),
        -1,
        request,
        pipeline,
        request.arm,
        output_dir=tmp_path,
    )
    assert bad_index.status == "REVIEW"
    assert bad_index.value is None
    assert bad_index.reasons == ["INPUT_LIMIT"]


def test_v3_0_real_ingest_and_locate_boxes(tmp_path):
    case = load_case("common")
    page = render((FIXTURES / "common.png").read_bytes(), 0, output_dir=tmp_path)
    assert not isinstance(page, Fault)

    witness = _LocateWithFixtureWordsWitness(case).extract(page, "en")
    assert witness.status == "read"
    assert len(witness.tables) >= 1
    assert len(witness.cells) >= 1

    boxes = extract_boxes(witness)
    assert len(boxes["tables"]) == len(witness.tables)
    assert len(boxes["cells"]) == len(witness.cells)
    for item in boxes["tables"] + boxes["cells"]:
        b = item["bbox"]
        assert 0 <= b["x0"] < b["x1"] <= page.width
        assert 0 <= b["y0"] < b["y1"] <= page.height


def test_v3_0_pipeline_end_to_end_accept(tmp_path):
    case = load_case("common")
    request, _ = load_request_page("common")
    request = request.model_copy(update={"page_hash": "0" * 64})
    pipeline = Pipeline(
        AlignedFakeReader(case),
        _LocateWithFixtureWordsWitness(case),
        AlignedFakeReconciler(case),
        {"allow_common": True},
    )

    decision = ingest_and_run(
        (FIXTURES / "common.png").read_bytes(),
        0,
        request,
        pipeline,
        request.arm,
        output_dir=tmp_path,
    )
    assert decision.status == "ACCEPT"
    assert decision.value == case["gold"]["value"]
    assert decision.page_hash != request.page_hash


def test_v3_0_pipeline_witness_fault_routes_to_review(tmp_path):
    class _FailingWitness:
        def extract(self, page, lang="en"):
            return Witness(
                run_id=page.run_id,
                page_hash=page.page_hash,
                arm=page.arm,
                engine="tesserocr",
                engine_version="test",
                box_level="word",
                status="not_run",
                fault=Fault(code="OCR_FAULT", detail="simulated"),
            )

    case = load_case("common")
    request, _ = load_request_page("common")
    pipeline = Pipeline(
        AlignedFakeReader(case),
        _FailingWitness(),
        AlignedFakeReconciler(case),
        {"allow_common": True},
    )

    decision = ingest_and_run(
        (FIXTURES / "common.png").read_bytes(),
        0,
        request,
        pipeline,
        request.arm,
        output_dir=tmp_path,
    )
    assert decision.status == "REVIEW"
    assert decision.value is None
    assert decision.reasons == ["FAULT"]


@pytest.mark.skipif(not TESSDATA_ENG.exists(), reason="private/tessdata/eng.traineddata not present")
def test_v3_0_real_tesseract_smoke(tmp_path):
    page = render((FIXTURES / "common.png").read_bytes(), 0, output_dir=tmp_path)
    assert not isinstance(page, Fault)

    witness = RealWitness(tessdata=str(TESSDATA_ENG.parent)).extract(page, "en")
    assert witness.status == "read"
    assert len(witness.words) > 0
    assert len(witness.tables) >= 1
