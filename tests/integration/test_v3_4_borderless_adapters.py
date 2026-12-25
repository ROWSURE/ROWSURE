"""Integration tests for v3.4: borderless generic_lookup and FinTabNetQA/TORQUE adapters."""
from PIL import Image, ImageDraw

from rowsure import arms
from rowsure.adapters import fintabnetqa_item, torque_item
from rowsure.contracts import Read, ReadCell, Request, Witness, Word
from rowsure.ingest import render
from rowsure.locate import locate


def _make_borderless_table(tmp_path, idx):
    """Render a borderless table (horizontal header rule only, no vertical lines) and word boxes."""
    img = Image.new("RGB", (600, 220), "white")
    draw = ImageDraw.Draw(img)
    # Horizontal header underline only (aligned with word-box span, no vertical dividers)
    draw.line([45, 85, 485, 85], fill="black", width=1)
    png_path = tmp_path / f"borderless_{idx}.png"
    img.save(png_path)

    val_a = str(100 + idx * 10)
    val_b = str(200 + idx * 10)
    words = [
        Word(bbox={"x0": 40, "y0": 50, "x1": 120, "y1": 70}, raw_text="Metric"),
        Word(bbox={"x0": 240, "y0": 50, "x1": 310, "y1": 70}, raw_text="2025"),
        Word(bbox={"x0": 420, "y0": 50, "x1": 490, "y1": 70}, raw_text="2026"),
        Word(bbox={"x0": 40, "y0": 100, "x1": 120, "y1": 120}, raw_text="Revenue"),
        Word(bbox={"x0": 240, "y0": 100, "x1": 300, "y1": 120}, raw_text=val_a),
        Word(bbox={"x0": 420, "y0": 100, "x1": 480, "y1": 120}, raw_text=val_b),
        Word(bbox={"x0": 40, "y0": 145, "x1": 120, "y1": 165}, raw_text="Expense"),
        Word(bbox={"x0": 240, "y0": 145, "x1": 300, "y1": 165}, raw_text="50"),
        Word(bbox={"x0": 420, "y0": 145, "x1": 480, "y1": 165}, raw_text="60"),
    ]
    page = render(png_path.read_bytes(), 0, output_dir=tmp_path, run_id=f"ft-{idx}", arm="F")
    raw_text = f"Metric 2025 2026 Revenue {val_a} {val_b} Expense 50 60"
    base_w = Witness(
        run_id=page.run_id,
        page_hash=page.page_hash,
        arm="F",
        engine="tesserocr",
        engine_version="test",
        box_level="word",
        status="read",
        words=words,
        raw_text=raw_text,
    )
    witness = locate(page, base_w)
    q, gold = fintabnetqa_item(
        {
            "id": str(idx),
            "question": "What is Revenue in 2026?",
            "answer": val_b,
            "html": "<table><tr><td>secret</td></tr></table>",
        },
        run_id=page.run_id,
        page_hash=page.page_hash,
        page_id=page.page_id,
        arm="F",
    )
    read = Read(
        run_id=page.run_id,
        page_hash=page.page_hash,
        arm="B1",
        request_id=q.request_id,
        prompt_id="block_json",
        status="ok",
        row="Revenue",
        column="2026",
        cells=[
            ReadCell(column="2025", raw=val_a, note=None, header_path=["2025"]),
            ReadCell(column="2026", raw=val_b, note=None, header_path=["2026"]),
        ],
        primary=val_b,
        origin="injected",
    )
    return q, page, read, witness, gold


def test_v3_4_ten_borderless_fintabnetqa_tables(tmp_path):
    for arm in ("S", "U", "I", "F"):
        correct = 0
        wrong = 0
        for idx in range(10):
            q, page, read, witness, gold = _make_borderless_table(tmp_path, idx)
            dec = arms.run(
                q.model_copy(update={"arm": arm}),
                page.model_copy(update={"arm": arm}),
                {"B1": read},
                witness.model_copy(update={"arm": arm}),
                arm,
            )
            if dec.status == "ACCEPT":
                if dec.value == gold.value:
                    correct += 1
                else:
                    wrong += 1
        assert correct >= 5
        assert wrong == 0


def test_v3_4_campus_fee_still_rejects_borderless_no_grid(tmp_path):
    _, page, read, witness, _ = _make_borderless_table(tmp_path, 0)
    q_fee = Request(
        run_id=page.run_id,
        page_hash=page.page_hash,
        arm="F",
        request_id="q-fee-borderless",
        page_id=page.page_id,
        adapter="campus_fee",
        mode="specific",
        programme="Revenue",
        row="Revenue",
        column="2026",
        basis="year",
        currency="INR",
        is_table_crop=False,
    )
    r_fee = read.model_copy(update={"request_id": q_fee.request_id, "basis": "year", "currency": "INR"})
    w_fee = witness.model_copy(update={"raw_text": witness.raw_text + " year INR"})
    dec = arms.run(q_fee, page, {"B1": r_fee}, w_fee, "F")
    assert dec.status == "REVIEW"
    assert dec.reasons == ["NO_GRID"]


def test_v3_4_inventory_arms_check_gap_count_on_borderless(tmp_path):
    q, page, read, witness, _ = _make_borderless_table(tmp_path, 0)
    w_mismatch = witness.model_copy(deep=True)
    w_mismatch.tables[0].n_cols_gutters = 3
    for arm in ("I", "F"):
        dec = arms.run(
            q.model_copy(update={"arm": arm}),
            page.model_copy(update={"arm": arm}),
            {"B1": read},
            w_mismatch.model_copy(update={"arm": arm}),
            arm,
        )
        assert dec.status == "REVIEW"
        assert dec.reasons == ["COUNT_MISMATCH"]


def test_v3_4_public_adapters_isolate_gold_from_request():
    raw_ft = {
        "id": "42",
        "question": "What was net income in 2025?",
        "answer": "4500",
        "html": "<table><td>LEAK_HTML</td></table>",
        "markdown": "| LEAK_MD |",
        "row": "LEAK_ROW",
        "column": "LEAK_COL",
        "source_cell": ["p1/t1/r1/c1"],
    }
    q_ft, g_ft = fintabnetqa_item(raw_ft, run_id="r1", page_hash="a" * 64, page_id="p1")
    dumped = q_ft.model_dump_json()
    for secret in ("4500", "LEAK_HTML", "LEAK_MD", "LEAK_ROW", "LEAK_COL"):
        assert secret not in dumped
    assert g_ft.value == "4500"
    assert g_ft.truth_source == "published"

    raw_tq = {
        "question_id": "hi-7",
        "question": "2026 में शुल्क कितना है?",
        "answer": "12000",
        "family_id": "torque-hi",
    }
    q_tq, g_tq = torque_item(raw_tq, run_id="r1", page_hash="b" * 64, page_id="p2")
    assert q_tq.adapter == "generic_lookup"
    assert q_tq.mode == "question"
    assert "12000" not in q_tq.model_dump_json()
    assert g_tq.value == "12000"
