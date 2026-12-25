"""E1 follows the build plan's section 7 rule, on rows scored by value and physical cell."""
import json
from pathlib import Path

import pytest
import yaml

from evaluate import run_evaluation
from rowsure.contracts import Gold
from rowsure.fault_inject import make_clean_case
from rowsure.freeze import select_shipped_arm

CONFIG = Path(__file__).resolve().parents[2] / "configs" / "experiments.yaml"


def _rows(correct, wrong, n=138):
    return [
        dict(
            id=f"q{i}",
            status="ACCEPT" if i < correct + wrong else "REVIEW",
            correct=i < correct,
            answerable=True,
            source_ok=i < correct if i < correct + wrong else None,
            seconds=0.0,
        )
        for i in range(n)
    ]


@pytest.mark.parametrize(
    "counts, expected",
    [
        # One wrong release costs five correct ones, not the whole arm.
        (dict(S=(60, 1), U=(0, 0), I=(0, 0), F=(0, 0)), "S"),
        (dict(S=(60, 2), U=(58, 1), I=(30, 0), F=(30, 0)), "U"),
        (dict(S=(60, 7), U=(30, 0), I=(20, 0), F=(20, 0)), "U"),
        # 1/138 is inside the two-point margin, 3/138 is outside it.
        (dict(S=(60, 0), U=(60, 0), I=(60, 0), F=(61, 0)), "S"),
        (dict(S=(60, 0), U=(60, 0), I=(60, 0), F=(63, 0)), "F"),
    ],
)
def test_selector_uses_correct_minus_five_wrong_and_ships_the_simpler_tie(counts, expected):
    shipped, scores = select_shipped_arm({a: _rows(*c) for a, c in counts.items()})
    assert shipped == expected
    for arm, (correct, wrong) in counts.items():
        assert scores[arm]["selection_score"] == pytest.approx(100 * (correct - 5 * wrong) / 138)
        assert scores[arm]["selection_score_10"] == pytest.approx(100 * (correct - 10 * wrong) / 138)


def test_two_point_margin_is_inclusive_and_per_100_requests():
    base = dict(S=(48, 0), U=(0, 0), I=(0, 0))
    assert select_shipped_arm({a: _rows(*c, n=100) for a, c in (base | dict(F=(50, 0))).items()})[0] == "S"
    assert select_shipped_arm({a: _rows(*c, n=100) for a, c in (base | dict(F=(51, 0))).items()})[0] == "F"


def test_selector_rejects_arms_scored_on_different_requests():
    rows = {a: _rows(1, 0, n=3) for a in "SUIF"}
    rows["F"] = _rows(1, 0, n=2)
    with pytest.raises(ValueError, match="same requests"):
        select_shipped_arm(rows)


def _item(index=0, *, mode="specific", value=None, prefix=None, answerable=True, complete=True):
    q, page, r, w, base, _, _ = make_clean_case(index, mode=mode)
    columns = (1, 2) if mode == "common" else (1,)
    return dict(
        request=q.model_dump(),
        page=page.model_dump(),
        reads={a: r.model_copy(update={"arm": a}).model_dump() for a in ("B0", "B1")},
        witness=w.model_dump(),
        gold=Gold(
            run_id=q.run_id,
            page_hash=q.page_hash,
            arm=q.arm,
            request_id=q.request_id,
            truth_source="double",
            readable=True,
            family_id=f"fam-{index}",
            parent_id=page.page_id,
            source_cell=[f"{prefix or page.page_id}/t1/r1/c{c}" for c in columns] if answerable else [],
            value=(value or base) if answerable else None,
            answerable=answerable,
        ).model_dump(),
        complete=complete,
    )


def _calibrate(tmp_path, items):
    cfg=tmp_path / 'configs'
    cfg.mkdir(parents=True,exist_ok=True)
    (cfg/'experiments.yaml').write_bytes(CONFIG.read_bytes())
    policy=yaml.safe_load((CONFIG.parent/'policy.yaml').read_bytes())
    policy['allow_common']=True
    (cfg/'policy.yaml').write_text(yaml.safe_dump(policy),encoding='utf8')
    scores = tmp_path / "scores.json"
    summary = run_evaluation(
        mode="replay", config_path=cfg/'experiments.yaml', split="calibration", seed=7301,
        out_dir=tmp_path / "report", items=items, calibration_scores_path=scores,
    )
    return summary, json.loads(scores.read_bytes())


@pytest.mark.parametrize("value", ["12000", "12,000", "₹12,000", "12000/-", "12,000.00"])
def test_amounts_are_compared_by_value(tmp_path, value):
    summary, scores = _calibrate(tmp_path, [_item(value=value)])
    assert (summary["C"], summary["W"]) == (1, 0)
    assert {a: (s["accepted"], s["wrong"]) for a, s in scores.items()} == {a: (1, 0) for a in "SUIF"}


def test_a_different_amount_or_cell_is_still_wrong(tmp_path):
    assert _calibrate(tmp_path / "value", [_item(value="12,001")])[0]["W"] == 1
    item = _item()
    item["gold"]["source_cell"] = ["p-fi-0/t1/r1/c2"]
    assert _calibrate(tmp_path / "cell", [item])[0]["W"] == 1


def test_label_sources_may_carry_the_request_id_but_not_a_foreign_one(tmp_path):
    summary, scores = _calibrate(tmp_path / "own", [_item(prefix="q-fi-0")])
    assert (summary["C"], summary["W"]) == (1, 0)
    assert scores["F"]["source_accuracy"] == 1.0
    with pytest.raises(ValueError, match="q-fi-0"):
        _calibrate(tmp_path / "foreign", [_item(prefix="q-fi-9")])


def test_unreadable_gold_amount_stops_instead_of_counting_as_wrong(tmp_path):
    with pytest.raises(ValueError, match="q-fi-0"):
        _calibrate(tmp_path, [_item(value="twelve thousand")])


def test_safe_common_release_keeps_common_mode_on(tmp_path):
    summary, scores = _calibrate(tmp_path, [_item(mode="common")])
    assert summary["common_mode"] == {"allowed": True, "unsafe_requests": []}
    assert scores["F"]["accepted"] == 1


@pytest.mark.parametrize(
    "bad",
    [
        dict(mode="common", value="99,000"),
        dict(mode="common", answerable=False, complete=False),
        dict(mode="specific", complete=False),
    ],
)
def test_unsafe_release_switches_common_mode_off_before_selection(tmp_path, bad):
    summary, scores = _calibrate(tmp_path, [_item(0, mode="common"), _item(1, **bad)])
    assert summary["common_mode"] == {"allowed": False, "unsafe_requests": ["q-fi-1"]}
    # Both common items are held after the switch, so only a specific release can remain.
    assert scores["F"]["accepted"] == (bad["mode"] == "specific")


def test_calibration_requires_the_labelled_scope(tmp_path):
    item = _item()
    del item["complete"]
    with pytest.raises(ValueError, match="complete"):
        _calibrate(tmp_path, [item])


def test_selection_without_any_release_is_flagged(tmp_path):
    item = _item()
    item["reads"]["B1"]["primary"] = "99,000"
    summary, _ = _calibrate(tmp_path, [item])
    assert summary["shipped_arm"] == "S"
    assert "no candidate arm released" in summary["warning"]
