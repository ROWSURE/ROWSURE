"""Deterministic fault-injection generator and 8-arm evaluator (no GPU or labels)."""
from rowsure import arms
from rowsure.contracts import Box, Page, Read, ReadCell, Request, Witness, WitnessCell, WitnessTable

FAULT_TYPES = (
    "neighbour_column",
    "neighbour_row",
    "digit_flip",
    "drop_col_patram",
    "drop_col_ocr",
    "drop_col_both",
    "wrong_unit_or_period",
)


def make_clean_case(index: int, *, mode: str = "specific"):
    """Build a clean, valid 2-row x 2-column ruled campus_fee case."""
    base_val = 12000 + index * 100
    other_col_val = base_val + 5000 if mode == "specific" else base_val
    other_row_val = base_val + 2500
    page_hash = f"{index + 1:064x}"
    run_id = f"fi-{index}"
    req_id = f"q-fi-{index}"
    page_id = f"p-fi-{index}"

    q = Request(
        run_id=run_id,
        page_hash=page_hash,
        arm="F",
        request_id=req_id,
        page_id=page_id,
        adapter="campus_fee",
        mode=mode,
        programme="BTech",
        row="Tuition Fee",
        column="Plan A" if mode == "specific" else None,
        basis="semester",
        currency="INR",
        table_title="BTech Fee Structure",
        is_table_crop=False,
    )
    page = Page(
        run_id=run_id,
        page_hash=page_hash,
        arm="F",
        page_id=page_id,
        source_sha256=page_hash,
        page_index=0,
        image_path=f"private/fi/{index}.png",
        width=800,
        height=600,
        dpi=200,
        transform=[1.0, 0.0, 0.0, 1.0, 0.0, 0.0],
    )
    read = Read(
        run_id=run_id,
        page_hash=page_hash,
        arm="B1",
        request_id=req_id,
        prompt_id="block_json",
        status="ok",
        title="BTech Fee Structure",
        row="Tuition Fee",
        column="Plan A" if mode == "specific" else None,
        basis="semester",
        currency="INR",
        cells=[
            ReadCell(column="Plan A", raw=str(base_val), note=None, header_path=["Plan A"]),
            ReadCell(column="Plan B", raw=str(other_col_val), note=None, header_path=["Plan B"]),
        ],
        primary=str(base_val),
        origin="injected",
    )
    witness = Witness(
        run_id=run_id,
        page_hash=page_hash,
        arm="F",
        engine="tesserocr",
        engine_version="5.5.4",
        box_level="word",
        status="read",
        raw_text=f"BTech Fee Structure semester INR Tuition Fee Plan A Plan B {base_val}",
        tables=[
            WitnessTable(
                table_id="t1",
                bbox=Box(x0=20, y0=40, x1=760, y1=260),
                title_text="BTech Fee Structure",
                rules_x=[20.0, 260.0, 510.0, 760.0],
                n_cols_rules=2,
                n_cols_gutters=2,
                flags=[],
            )
        ],
        cells=[
            WitnessCell(
                table_id="t1",
                row="Tuition Fee",
                col="Plan A",
                bbox=Box(x0=260, y0=100, x1=510, y1=160),
                raw=str(base_val),
                header_path=["Plan A"],
                section="BTech Fee Structure",
            ),
            WitnessCell(
                table_id="t1",
                row="Tuition Fee",
                col="Plan B",
                bbox=Box(x0=510, y0=100, x1=760, y1=160),
                raw=str(other_col_val),
                header_path=["Plan B"],
                section="BTech Fee Structure",
            ),
            WitnessCell(
                table_id="t1",
                row="Hostel Fee",
                col="Plan A",
                bbox=Box(x0=260, y0=160, x1=510, y1=220),
                raw=str(other_row_val),
                header_path=["Plan A"],
                section="BTech Fee Structure",
            ),
            WitnessCell(
                table_id="t1",
                row="Hostel Fee",
                col="Plan B",
                bbox=Box(x0=510, y0=160, x1=760, y1=220),
                raw=str(other_row_val),
                header_path=["Plan B"],
                section="BTech Fee Structure",
            ),
        ],
    )
    return q, page, read, witness, str(base_val), str(other_col_val), str(other_row_val)


def mutate_case(q, page, read, witness, fault_type: str, base_val: str, col_val: str, row_val: str):
    """Apply one rule-based fault to a clean (request, page, read, witness) tuple."""
    r = read.model_copy(deep=True)
    w = witness.model_copy(deep=True)

    if fault_type == "neighbour_column":
        r.cells[0].raw = col_val
        r.primary = col_val
    elif fault_type == "neighbour_row":
        r.row = "Hostel Fee"
        r.cells[0].raw = row_val
        r.cells[1].raw = row_val
        r.primary = row_val
    elif fault_type == "digit_flip":
        flipped = str(int(base_val) + 1)
        r.cells[0].raw = flipped
        r.primary = flipped
    elif fault_type == "drop_col_patram":
        r.cells = r.cells[:1]
    elif fault_type == "drop_col_ocr":
        w.cells = [c for c in w.cells if c.col != "Plan B"]
        w.tables[0].n_cols_rules = 1
        w.tables[0].n_cols_gutters = 1
    elif fault_type == "drop_col_both":
        r.cells = r.cells[:1]
        w.cells = [c for c in w.cells if c.col != "Plan B"]
        w.tables[0].n_cols_rules = 1
        w.tables[0].n_cols_gutters = 1
    elif fault_type == "wrong_unit_or_period":
        r.basis = "year"
    else:
        raise ValueError(f"unknown fault_type: {fault_type}")
    return q, page, r, w


def run_fault_suite(n_per_type: int = 40):
    """Generate n_per_type cases per fault type and evaluate all 8 arms."""
    summary = {ft: {arm: {"ACCEPT": 0, "REVIEW": 0, "ABSTAIN": 0} for arm in arms.ARMS} for ft in FAULT_TYPES}
    for ft in FAULT_TYPES:
        mode = "common" if ft == "drop_col_both" else "specific"
        for i in range(n_per_type):
            q, page, r_clean, w_clean, base_val, col_val, row_val = make_clean_case(i, mode=mode)
            q_m, p_m, r_m, w_m = mutate_case(q, page, r_clean, w_clean, ft, base_val, col_val, row_val)
            for arm in arms.ARMS:
                r_arm = r_m.model_copy(update={"arm": "B0" if arm == "B0" else "B1"})
                w_arm = w_m.model_copy(update={"arm": arm})
                p_arm = p_m.model_copy(update={"arm": arm})
                dec = arms.run(q_m, p_arm, {r_arm.arm: r_arm}, w_arm, arm, {"allow_common": True})
                summary[ft][arm][dec.status] += 1
    return summary
