"""Integration and unit tests for v3.6: evaluate.py fresh/replay, 10 files, and family stats."""
import csv
import json
import math
from pathlib import Path

import pytest

from evaluate import run_evaluation, score
from rowsure.contracts import Gold
from rowsure.fault_inject import make_clean_case
from rowsure.metrics import family_stats

CONFIG = Path(__file__).resolve().parents[2] / "configs" / "experiments.yaml"
TEN_FILES = (
    "manifest.json",
    "predictions.jsonl",
    "decisions.jsonl",
    "metrics.csv",
    "slices.csv",
    "paired.csv",
    "risk_coverage.svg",
    "accuracy_review.svg",
    "failures.md",
    "resources.json",
)


def _sample_items(n=4):
    items = []
    for i in range(n):
        q, page, r, w, base_val, _, _ = make_clean_case(i, mode="specific")
        g = Gold(
            run_id=q.run_id,
            page_hash=q.page_hash,
            arm=q.arm,
            request_id=q.request_id,
            truth_source="generator_plus_key",
            readable=True,
            family_id=f"fam-{i // 2}",
            parent_id=page.page_id,
            source_cell=[f"{page.page_id}/t1/r1/c1"],
            value=base_val,
            answerable=True,
        )
        items.append({"request": q, "page": page, "read": r, "witness": w, "gold": g})
    return items


def test_v3_6_fresh_matches_replay_and_writes_ten_files(tmp_path):
    items = _sample_items(4)
    replay_dir = tmp_path / "replay"
    fresh_dir = tmp_path / "fresh"

    s_replay = run_evaluation(
        mode="replay",
        config_path=CONFIG,
        split="custom",
        seed=7301,
        out_dir=replay_dir,
        items=items,
    )
    s_fresh = run_evaluation(
        mode="fresh",
        config_path=CONFIG,
        split="custom",
        seed=7301,
        out_dir=fresh_dir,
        items=items,
        reader_factory=lambda it: type("_R", (), {"read": lambda self, p, q, a: it["read"]})(),
        witness_factory=lambda it: type("_W", (), {"extract": lambda self, p, lang="en": it["witness"]})(),
    )
    assert s_replay == s_fresh == {"N": 4, "A": 4, "R": 0, "Z": 0, "C": 4, "W": 0}
    assert (replay_dir / "decisions.jsonl").read_text() == (fresh_dir / "decisions.jsonl").read_text()
    assert (replay_dir / "metrics.csv").read_text() == (fresh_dir / "metrics.csv").read_text()

    for fname in TEN_FILES:
        p = replay_dir / fname
        assert p.exists() and p.stat().st_size > 0
    assert json.loads((replay_dir / "manifest.json").read_text())["count"] == 4
    assert "<svg" in (replay_dir / "risk_coverage.svg").read_text()
    assert "<svg" in (replay_dir / "accuracy_review.svg").read_text()
    with (replay_dir / "metrics.csv").open() as f:
        rows = list(csv.DictReader(f))
        assert len(rows) == 8


def test_replay_keeps_b0_separate_and_writes_calibration_scores(tmp_path):
    item, = _sample_items(1)
    read = item.pop("read")
    item["reads"] = {
        "B0": read.model_copy(update={"arm": "B0", "primary": "1", "prompt_id": "direct"}),
        "B1": read.model_copy(update={"arm": "B1"}),
    }
    item["complete"] = True
    scores = tmp_path / "calibration.json"
    summary = run_evaluation(
        mode="replay", config_path=CONFIG, split="calibration", seed=7301,
        out_dir=tmp_path / "report", items=[item], calibration_scores_path=scores,
    )
    assert summary["shipped_arm"] in {"S", "U", "I", "F"}
    assert set(json.loads(scores.read_bytes())) == {"S", "U", "I", "F"}
    with (tmp_path / "report/metrics.csv").open() as f:
        rows = {row["arm"]: row for row in csv.DictReader(f)}
    assert float(rows["B0"]["silent_errors"]) == 1.0
    assert float(rows["B1"]["silent_errors"]) == 0.0


def test_v3_6_family_stats_four_hand_worked_cases():
    # Case 1 & 4: 0 errors across 20 accepted items -> exact 95% upper bound & non-[0,0] bootstrap
    zero_base = [
        {"request_id": f"q{i}", "family_id": f"f{i // 5}", "status": "ACCEPT", "correct": True}
        for i in range(20)
    ]
    res0 = family_stats(zero_base, zero_base, seed=7301, n_boot=500)
    assert math.isclose(res0["exact_upper_95"], 1.0 - 0.05 ** (1.0 / 20), rel_tol=1e-9)
    assert res0["bootstrap_ci"] != [0.0, 0.0]
    assert res0["bootstrap_ci"][0] < res0["bootstrap_ci"][1]

    # Case 2 & 3: nonzero wrong-per-100 t-interval & positive withheld-error enrichment
    base_rows = [
        # fam A: 2 items, 1 wrong withheld by arm, 1 right accepted by arm
        {"request_id": "a1", "family_id": "A", "status": "ACCEPT", "correct": False},
        {"request_id": "a2", "family_id": "A", "status": "ACCEPT", "correct": True},
        # fam B: 2 items, 1 wrong withheld by arm, 1 right accepted by arm
        {"request_id": "b1", "family_id": "B", "status": "ACCEPT", "correct": False},
        {"request_id": "b2", "family_id": "B", "status": "ACCEPT", "correct": True},
    ]
    arm_rows = [
        {"request_id": "a1", "family_id": "A", "status": "REVIEW", "correct": False},
        {"request_id": "a2", "family_id": "A", "status": "ACCEPT", "correct": True},
        {"request_id": "b1", "family_id": "B", "status": "REVIEW", "correct": False},
        {"request_id": "b2", "family_id": "B", "status": "ACCEPT", "correct": True},
    ]
    res = family_stats(base_rows, arm_rows, seed=7301, n_boot=500)
    assert res["counts"]["wrong_blocked"] == 2
    assert res["counts"]["families_with_blocks"] == 2
    assert res["wrong_per_100_diff"] == 50.0
    assert res["enrichment_mean"] == 1.0
    assert len(res["loo_range"]) == 2


def test_v3_6_rejects_duplicate_and_missing_request_ids(tmp_path):
    items = _sample_items(2)
    dup_items = [items[0], items[0]]
    with pytest.raises(ValueError, match="duplicate"):
        run_evaluation(
            mode="replay", config_path=CONFIG, split="custom", seed=7301, out_dir=tmp_path, items=dup_items
        )
    with pytest.raises(ValueError, match="mismatch"):
        score([], [items[0]["gold"]])
