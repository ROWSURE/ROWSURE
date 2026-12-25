"""Fault-injection integration tests (40 per fault type across all 8 arms)."""
from rowsure.fault_inject import FAULT_TYPES, make_clean_case, run_fault_suite
from rowsure import arms


def test_fault_injection_clean_baseline_accepts_all_checked_arms():
    q, page, r, w, base_val, _, _ = make_clean_case(0, mode="specific")
    for arm in ("S", "U", "I", "F", "G"):
        dec = arms.run(
            q,
            page.model_copy(update={"arm": arm}),
            {"B1": r},
            w.model_copy(update={"arm": arm}),
            arm,
            {"allow_common": True},
        )
        assert dec.status == "ACCEPT"
        assert dec.value == base_val


def test_fault_injection_40_per_type_blocks_single_faults():
    summary = run_fault_suite(n_per_type=40)
    assert set(summary.keys()) == set(FAULT_TYPES)

    # All checked arms must block single-cell value/row/unit/period faults (0 wrong ACCEPTs)
    for ft in (
        "neighbour_column",
        "neighbour_row",
        "digit_flip",
        "wrong_unit_or_period",
    ):
        for arm in ("S", "U", "I", "F", "G"):
            assert summary[ft][arm]["ACCEPT"] == 0, f"{ft} leaked on {arm}"
            assert summary[ft][arm]["REVIEW"] == 40
        # Unverified reader controls B0/B1 accept the mutated read
        assert summary[ft]["B1"]["ACCEPT"] == 40

    # Inventory arms (I, F) must block dropped columns on either side (Patram or OCR)
    for ft in ("drop_col_patram", "drop_col_ocr"):
        for arm in ("I", "F"):
            assert summary[ft][arm]["ACCEPT"] == 0, f"{ft} leaked on {arm}"
            assert summary[ft][arm]["REVIEW"] == 40

    # Common mode with both sides dropping the same column requires >=2 slots, so all checked arms hold
    for arm in ("S", "U", "I", "F", "G"):
        assert summary["drop_col_both"][arm]["REVIEW"] == 40
