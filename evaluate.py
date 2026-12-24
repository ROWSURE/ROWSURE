"""Evaluation runner supporting fresh and zero-call replay modes (§10.6)."""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from rowsure import arms  # noqa: E402
from rowsure.contracts import Decision, Gold, Page, Read, Request, Witness  # noqa: E402
from rowsure.fakes import FakeReader, FakeWitness, load_case, load_request_page  # noqa: E402
from rowsure.metrics import family_stats, metrics, write_evaluation_bundle  # noqa: E402
from rowsure.pipeline import fake_pipeline  # noqa: E402


def score(decisions: list[Decision], gold: list[Gold]):
    truth = {g.request_id: g for g in gold}
    if len(truth) != len(gold) or len({d.request_id for d in decisions}) != len(decisions):
        raise ValueError("duplicate request ID")
    if {d.request_id for d in decisions} != truth.keys():
        raise ValueError("decision and gold ID mismatch")
    counts = Counter(d.status for d in decisions)
    accepted = [d for d in decisions if d.status == "ACCEPT"]
    correct = sum(
        truth[d.request_id].answerable
        and d.value == truth[d.request_id].value
        and (d.arm in ("B0", "B1") or set(d.sources) == set(truth[d.request_id].source_cell))
        for d in accepted
    )
    return dict(
        N=len(decisions),
        A=counts["ACCEPT"],
        R=counts["REVIEW"],
        Z=counts["ABSTAIN"],
        C=correct,
        W=len(accepted) - correct,
    )


def _eval_row(d: Decision, g: Gold):
    ok = (
        d.status == "ACCEPT"
        and g.answerable
        and d.value == g.value
        and (d.arm in ("B0", "B1") or not g.source_cell or set(d.sources) == set(g.source_cell))
    )
    return dict(
        id=d.request_id,
        request_id=d.request_id,
        family_id=g.family_id,
        parent_id=g.parent_id,
        mode="specific",
        answerable=g.answerable,
        complete=True,
        cell_exists=bool(g.source_cell),
        witness_found=True,
        witness_saw_value=True,
        used_source=bool(set(d.sources) & set(g.source_cell)),
        status=d.status,
        reasons=d.reasons,
        correct=ok,
        wrong=d.status == "ACCEPT" and not ok,
        source_ok=None if d.arm in ("B0", "B1") else set(d.sources) == set(g.source_cell),
        seconds=0.0,
    )


def run_evaluation(
    *,
    mode: str,
    config_path: Path,
    split: str,
    seed: int,
    out_dir: Path | None = None,
    items: list[dict] | None = None,
    reader_factory=None,
    witness_factory=None,
    calibration_scores_path: Path | None = None,
):
    """Run fresh or zero-call replay evaluation and write all 10 §10.6 output files."""
    start = time.perf_counter()
    config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    target_dir = Path(out_dir) if out_dir is not None else Path("private") / "eval" / split

    decisions, gold = [], []
    arm_rows = {a: [] for a in arms.ARMS}
    predictions_out, decisions_out = [], []

    if items is None and split == "smoke":
        for name in config["splits"]["smoke"]:
            case = load_case(name)
            q, page = load_request_page(name)
            g = Gold.model_validate(case["gold"])
            if mode == "fresh" and reader_factory and witness_factory:
                r = reader_factory(case).read(page, q, q.arm)
                w = witness_factory(case).extract(page, "en")
            else:
                r = FakeReader(case).read(page, q, q.arm)
                w = FakeWitness(case).extract(page, "en")
            d = fake_pipeline(name).run(q, page, q.arm)
            decisions.append(d)
            gold.append(g)
            predictions_out.append(r.model_dump())
            decisions_out.append(d.model_dump())
            for arm in arms.ARMS:
                q_a = q.model_copy(update={"arm": arm})
                p_a = page.model_copy(update={"arm": arm})
                r_a = r.model_copy(update={"arm": "B0" if arm == "B0" else "B1"})
                w_a = w.model_copy(update={"arm": arm})
                d_a = arms.run(q_a, p_a, {r_a.arm: r_a}, w_a, arm, {"allow_common": True})
                arm_rows[arm].append(_eval_row(d_a, g))
    else:
        if not items:
            raise ValueError(f"no input records for split {split}")
        records = items
        seen_ids = set()
        for item in records:
            q = Request.model_validate(item["request"])
            if q.request_id in seen_ids:
                raise ValueError(f"duplicate request_id: {q.request_id}")
            seen_ids.add(q.request_id)
            page = Page.model_validate(item["page"])
            g = Gold.model_validate(item["gold"])
            if g.request_id != q.request_id:
                raise ValueError("decision and gold ID mismatch")
            if mode == "replay" and "reads" in item:
                reads = {arm: Read.model_validate(data) for arm, data in item["reads"].items()}
                if set(reads) != {"B0", "B1"} or any(
                    (r.arm, r.request_id, r.page_hash, r.run_id) != (a, q.request_id, q.page_hash, q.run_id)
                    for a, r in reads.items()
                ):
                    raise ValueError(f"invalid B0/B1 replay pair for {q.request_id}")
                w = Witness.model_validate(item["witness"])
            elif mode == "fresh":
                if reader_factory is None or witness_factory is None:
                    raise ValueError("fresh mode requires reader_factory and witness_factory")
                r = reader_factory(item).read(page, q, "B1")
                w = witness_factory(item).extract(page, "en")
                reads = {a: r.model_copy(update={"arm": a}) for a in ("B0", "B1")}
            else:
                r = Read.model_validate(item["read"])
                w = Witness.model_validate(item["witness"])
                reads = {a: r.model_copy(update={"arm": a}) for a in ("B0", "B1")}
            predictions_out.extend(r.model_dump() for r in reads.values())
            gold.append(g)
            for arm in arms.ARMS:
                q_a = q.model_copy(update={"arm": arm})
                p_a = page.model_copy(update={"arm": arm})
                w_a = w.model_copy(update={"arm": arm})
                d_a = arms.run(q_a, p_a, reads, w_a, arm, {"allow_common": True})
                arm_rows[arm].append(_eval_row(d_a, g))
                if arm == q.arm:
                    decisions.append(d_a)
                    decisions_out.append(d_a.model_dump())

    summary = score(decisions, gold) if gold else dict(N=0, A=0, R=0, Z=0, C=0, W=0)
    metrics_rows = [dict(arm=a, **metrics(arm_rows[a])) for a in arms.ARMS if arm_rows[a]]
    slices_rows = [
        dict(split=split, arm=a, n=len(arm_rows[a]), correct=sum(r["correct"] for r in arm_rows[a]))
        for a in arms.ARMS
        if arm_rows[a]
    ]
    paired_rows = []
    if arm_rows["B1"]:
        for a in arms.ARMS:
            if arm_rows[a]:
                fs = family_stats(arm_rows["B1"], arm_rows[a], seed=seed, n_boot=200 if split == "smoke" else 10000)
                paired_rows.append(
                    dict(
                        arm=a,
                        wrong_per_100_diff=fs["wrong_per_100_diff"],
                        t_lo=fs["t_interval"][0],
                        t_hi=fs["t_interval"][1],
                        boot_lo=fs["bootstrap_ci"][0],
                        boot_hi=fs["bootstrap_ci"][1],
                        exact_upper_95=fs["exact_upper_95"],
                    )
                )
    failures = [d for d in decisions if d.status != "ACCEPT"]
    failures_md = "# Failures & Holds\n\n" + "\n".join(
        f"- `{d.request_id}` ({d.status}): {', '.join(d.reasons)}" for d in failures
    )
    write_evaluation_bundle(
        target_dir,
        manifest=dict(mode=mode, split=split, seed=seed, count=len(gold), summary=summary),
        predictions=predictions_out,
        decisions=decisions_out,
        metrics_rows=metrics_rows,
        slices_rows=slices_rows,
        paired_rows=paired_rows,
        failures_md=failures_md,
        resources=dict(mode=mode, split=split, elapsed_seconds=round(time.perf_counter() - start, 4)),
    )
    if calibration_scores_path is not None:
        from rowsure.freeze import select_shipped_arm
        from rowsure.runner import atomic, encode

        chosen_arm, scores = select_shipped_arm(arm_rows)
        atomic(calibration_scores_path, encode(scores))
        summary = dict(summary, shipped_arm=chosen_arm)
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["replay", "fresh"], required=True)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--split", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--items", type=Path, help="JSON records with request, page, B0/B1 reads, witness and gold")
    p.add_argument("--calibration-scores", type=Path, help="Select E1's arm and save the candidate scores")
    args = p.parse_args()
    if args.calibration_scores is not None and args.split != "calibration":
        p.error("--calibration-scores is only available on the calibration split")
    items = None
    if args.split != "smoke":
        if args.mode != "replay" or args.items is None:
            p.error("non-smoke runs use --mode replay --items PATH")
        items = json.loads(args.items.read_text(encoding="utf-8"))
        if not isinstance(items, list) or not items or any("reads" not in item for item in items):
            p.error("--items must contain a nonempty array with B0/B1 read pairs")
    summary = run_evaluation(
        mode=args.mode,
        config_path=args.config,
        split=args.split,
        seed=args.seed,
        out_dir=args.out,
        items=items,
        calibration_scores_path=args.calibration_scores,
    )
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
