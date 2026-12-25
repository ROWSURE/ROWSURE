"""Integration tests for v3.7: E1 calibration selection, D2 gold seal, and freeze.json."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from rowsure.contracts import Gold
from rowsure.freeze import REQUIRED_FREEZE_KEYS, build_freeze_record, seal_gold, select_shipped_arm

ROOT = Path(__file__).resolve().parents[2]


def _row(rid, *, status="ACCEPT", correct=True, source_ok=True):
    return dict(
        id=rid,
        parent="p1",
        mode="specific",
        answerable=True,
        complete=True,
        cell_exists=True,
        witness_found=True,
        witness_saw_value=True,
        used_source=True,
        status=status,
        reasons=["BOUND"],
        correct=correct,
        source_ok=source_ok,
        seconds=0.1,
    )


def test_v3_7_e1_select_shipped_arm():
    # S has 1 silent error; U has 50% yield; I and F have 100% yield and 0 errors -> I or F wins
    arm_rows = {
        "S": [_row("q1", correct=False), _row("q2", correct=True)],
        "U": [_row("q1", status="REVIEW", correct=False), _row("q2", correct=True)],
        "I": [_row("q1", correct=True), _row("q2", correct=True)],
        "F": [_row("q1", correct=True), _row("q2", correct=True)],
    }
    shipped, scores = select_shipped_arm(arm_rows)
    assert shipped in ("I", "F")
    assert set(scores.keys()) == {"S", "U", "I", "F"}
    assert scores["S"]["silent_errors"] == 0.5
    assert scores["F"]["correct_yield"] == 1.0


def test_v3_7_d2_seal_gold_canonical_and_tamper_evident():
    g1 = Gold(
        run_id="r1",
        page_hash="a" * 64,
        arm="F",
        request_id="q1",
        truth_source="double",
        readable=True,
        family_id="fam1",
        parent_id="p1",
        source_cell=["p1/t1/r1/c1"],
        value="12000",
        answerable=True,
    )
    g2 = g1.model_copy(update={"request_id": "q2", "value": "15000"})

    s_ab = seal_gold([g1, g2])
    s_ba = seal_gold([g2, g1])
    assert s_ab == s_ba
    assert s_ab["count"] == 2 and len(s_ab["sha256"]) == 64

    g2_mod = g2.model_copy(update={"value": "15001"})
    assert seal_gold([g1, g2_mod])["sha256"] != s_ab["sha256"]

    with pytest.raises(ValueError, match="duplicate"):
        seal_gold([g1, g1])


def test_v3_7_freeze_builder_and_cli(tmp_path):
    gold_hash = "b" * 64
    rec = build_freeze_record(shipped_arm="F", gold_sha256=gold_hash, root=ROOT)
    for key in REQUIRED_FREEZE_KEYS:
        assert key in rec and rec[key]
    assert rec["tag"] == "freeze-v1"
    assert rec["seed"] == 7301

    out_path = tmp_path / "freeze.json"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "freeze.py"),
            "--shipped-arm",
            "F",
            "--gold-sha256",
            gold_hash,
            "--out",
            str(out_path),
        ],
        cwd=ROOT,
        check=True,
    )
    loaded = json.loads(out_path.read_text(encoding="utf-8"))
    assert loaded["shipped_arm"] == "F"
    assert loaded["gold_sha256"] == gold_hash
