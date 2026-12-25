"""Post-freeze evaluation, isolated from the reader and selector."""

from pathlib import Path
import json
from rowsure.adapters import amount, key
from rowsure.arms import ARMS, replay
from rowsure.contracts import Read, Witness
from rowsure.runner import encode, digest, atomic, jobs
from rowsure.pilot import index, worker_hash
from rowsure.reconcile import matching


def rate(num, den):
    return num / den if den else None


def metrics(rows):
    n = len(rows)
    if not n or len({r["id"] for r in rows}) != n:
        raise ValueError("empty or duplicate results")
    a = [r for r in rows if r["status"] == "ACCEPT"]
    abstain = [r for r in rows if r["status"] == "ABSTAIN"]
    reviews = sum(r["status"] == "REVIEW" for r in rows)
    if len(a) + len(abstain) + reviews != n:
        raise ValueError("unknown status")
    good = sum(r["correct"] for r in a)
    wrong = len(a) - good
    negatives = sum(not r["answerable"] for r in rows)
    source = [r for r in a if r["source_ok"] is not None]
    return dict(
        n=n,
        accepted=len(a),
        wrong=wrong,
        reviewed=reviews,
        abstained=len(abstain),
        accepted_accuracy=rate(good, len(a)),
        selective_risk=rate(wrong, len(a)),
        coverage=len(a) / n,
        review=reviews / n,
        abstention=len(abstain) / n,
        correct_yield=good / n,
        silent_errors=wrong / n,
        wrong_on_unanswerable=rate(sum(not r["answerable"] for r in a), negatives),
        false_abstention=rate(sum(r["answerable"] for r in abstain), n - negatives),
        source_accuracy=rate(sum(r["source_ok"] for r in source), len(source)),
        joint_correct=sum(r["correct"] and r["source_ok"] is True for r in a),
        seconds=sum(r["seconds"] for r in rows),
    )


def gate(ledger, *, traps_passed=False):
    def accepted(item, a):
        return item[a]["status"] == "ACCEPT"

    def right(item, a):
        return accepted(item, a) and item[a]["correct"]

    def wrong(item, a):
        return accepted(item, a) and not item[a]["correct"]

    errs = {v["B1"]["parent"] for v in ledger if wrong(v, "B1")}
    blocked = [v for v in ledger if wrong(v, "U") and not accepted(v, "I")]
    saved = {v["U"]["parent"] for v in blocked}
    lost = sum(right(v, "U") and not right(v, "I") for v in ledger)
    gains = {
        v["F"]["parent"]
        for v in ledger
        if v["F"]["mode"] == "common"
        and right(v, "F")
        and v["F"]["source_ok"] is True
        and not right(v, "I")
    }
    harms = sum(wrong(v, "F") and not wrong(v, "I") for v in ledger)
    unsafe = sum(
        accepted(v, "F") and (not v["F"]["complete"] or v["F"]["source_ok"] is not True)
        for v in ledger
    )
    return dict(
        model_error_parents=len(errs),
        blocked_parents=len(saved),
        blocked=len(blocked),
        lost=lost,
        common_parents=len(gains),
        new_wrong=harms,
        unsafe_accepts=unsafe,
        common_requests=sum(v["F"]["mode"] == "common" for v in ledger),
        inventory="inconclusive"
        if len(errs) < 2
        else "advance"
        if len(saved) >= 2 and lost <= len(blocked)
        else "hold",
        common="advance"
        if len(errs) >= 2 and len(gains) >= 3 and not harms and not unsafe and traps_passed
        else "hold",
        traps_passed=traps_passed,
    )


def freeze(root, worker, ocr, out):
    import yaml

    config = yaml.safe_load(Path("configs/policy.yaml").read_text())
    run = json.loads((worker / "run.json").read_bytes())
    if run["settings"].get("tasks_hash") != worker_hash(root):
        raise ValueError("worker tasks changed")
    raw = (worker / "reads.json").read_bytes()
    if run["reads"] != digest(raw):
        raise ValueError("changed reads")
    rows = [Read.model_validate(v) for v in json.loads(raw)]
    by = {(r.request_id, r.arm): r for r in rows}
    witnesses = json.loads(ocr.read_bytes())
    work = list(jobs(root))
    ids = {q.request_id for q, _ in work}
    if (
        len(work) != 48
        or len(rows) != 96
        or set(by) != {(i, a) for i in ids for a in ("B0", "B1")}
        or set(witnesses) != ids
    ):
        raise ValueError("incomplete or duplicate records")
    predictions = []
    for q, p in work:
        reads = {a: by[q.request_id, a] for a in ("B0", "B1")}
        entry = witnesses[q.request_id]
        w = Witness.model_validate(entry["witness"])
        if not all(matching(q, r) for r in [*reads.values(), w]) or any(
            r.origin != "model" for r in reads.values()
        ):
            raise ValueError("foreign or injected result")
        decisions = replay(q, p, reads, w, config)
        addresses = [
            c
            for c in w.cells
            if key(c.row) == key(q.row)
            and (not q.column or key(q.column) == key(c.col))
            and key(c.section) == key(q.table_title)
        ]
        predictions.append(
            dict(
                id=q.request_id,
                page_hash=q.page_hash,
                mode=q.mode,
                decisions={a: d.model_dump() for a, d in decisions.items()},
                reader_cost={a: r.elapsed_seconds or 0 for a, r in reads.items()},
                faults={a: r.fault.code if r.fault else None for a, r in reads.items()},
                ocr_seconds=entry["seconds"],
                witness_found=bool(addresses),
                visible_candidates=[c.raw for c in addresses],
            )
        )
    payload = encode(
        dict(
            predictions=predictions,
            run=run,
            config=config,
            ocr=digest(ocr.read_bytes()),
            tasks=digest((root / "manifest.json").read_bytes()),
        )
    )
    out.mkdir(parents=True, exist_ok=True)
    with (out / "predictions.json").open("xb") as f:
        f.write(payload)
    atomic(out / "predictions.sha256", digest(payload).encode())


def score(root, out, traps_passed=False):
    pred = (out / "predictions.json").read_bytes()
    if digest(pred) != (out / "predictions.sha256").read_text():
        raise ValueError("predictions changed")
    batch = json.loads(pred)
    locked = (root / "review/locked.json").read_bytes()
    if digest(locked) != batch["run"]["settings"]["seal"]:
        raise ValueError("wrong label seal")
    truth = json.loads(locked)
    if (
        truth["manifest"] != batch["tasks"]
        or digest((root / "manifest.json").read_bytes()) != batch["tasks"]
    ):
        raise ValueError("changed manifest")
    gold = index(truth["labels"])
    manifest = index(json.loads((root / "manifest.json").read_bytes()))
    predictions = index(batch["predictions"])
    if not (set(manifest) == set(predictions) == set(gold)):
        raise ValueError("unpaired labels")
    ledger = []
    for uid, m in manifest.items():
        g = gold[uid]
        p = predictions[uid]
        if g["page_hash"] != p["page_hash"]:
            raise ValueError("image mismatch")

        def same(v):
            return g["answerable"] and amount("campus_fee", v) == amount("campus_fee", g["value"])

        arms = {}
        for arm, d in p["decisions"].items():
            model = "B0" if arm == "B0" else "B1"
            cost = (p["reader_cost"][model] if arm != "O" else 0) + (
                p["ocr_seconds"] if arm not in ("B0", "B1") else 0
            )
            arms[arm] = dict(
                id=uid,
                parent=m["parent_id"],
                mode=p["mode"],
                answerable=g["answerable"],
                complete=g["complete"],
                cell_exists=bool(g["sources"]),
                witness_found=p["witness_found"],
                witness_saw_value=any(same(v) for v in p["visible_candidates"]),
                used_source=bool(set(d["sources"]) & set(g["sources"])),
                status=d["status"],
                reasons=d["reasons"],
                correct=d["status"] == "ACCEPT" and same(d["value"]),
                source_ok=None if arm in ("B0", "B1") else sorted(d["sources"]) == g["sources"],
                seconds=cost,
            )
        ledger.append(arms)
    result = dict(
        arms={a: metrics([r[a] for r in ledger]) for a in ARMS},
        gate=gate(ledger, traps_passed=traps_passed),
        structured_faults=sum(bool(p["faults"]["B1"]) for p in predictions.values()),
        direct_correct_lost=sum(v["B0"]["correct"] and not v["B1"]["correct"] for v in ledger),
    )
    atomic(out / "ledger.json", encode(ledger))
    atomic(out / "summary.json", encode(result))
    return result


def i4_ablation(items, config=None):
    """Compare address-only, digits-only, and combined (both) evidence checks (I4)."""
    from rowsure.amounts import parse
    from rowsure.contracts import Decision
    from rowsure.policy import decide
    from rowsure.reconcile import build

    cfg = config if config is not None else {"allow_common": True}
    modes = ("address_only", "digits_only", "both")
    counts = {m: dict(total=0, accept=0, correct=0, wrong=0, review=0, abstain=0) for m in modes}

    def record(mode, decision, gold):
        c = counts[mode]
        c["total"] += 1
        if decision.status == "ACCEPT":
            c["accept"] += 1
            ok = (
                gold.answerable
                and parse(gold_adapter[mode], decision.value) == parse(gold_adapter[mode], gold.value)
                and (not gold.source_cell or set(decision.sources) == set(gold.source_cell))
            )
            c["correct" if ok else "wrong"] += 1
        elif decision.status == "ABSTAIN":
            c["abstain"] += 1
        else:
            c["review"] += 1

    for q, page, read, witness, gold in items:
        gold_adapter = {m: q.adapter for m in modes}
        e = build(q, page, [read], witness, q.adapter)
        both_dec = decide(e, cfg)
        record("both", both_dec, gold)

        addr_slots = [s.model_copy(update=dict(witness=s.patram, supported=True)) for s in e.slots]
        addr_e = e.model_copy(update=dict(slots=addr_slots, readings_agree=True, support="SAME_VALUE"))
        record("address_only", decide(addr_e, cfg), gold)

        p_val = parse(q.adapter, read.primary)
        matched = [
            f"{q.page_id}/{c.table_id}"
            for c in witness.cells
            if p_val is not None and parse(q.adapter, c.raw) == p_val
        ]
        if p_val is not None and matched:
            digits_dec = Decision(
                run_id=q.run_id,
                page_hash=q.page_hash,
                arm=q.arm,
                request_id=q.request_id,
                status="ACCEPT",
                value=read.primary,
                reasons=["DIGITS_ONLY"],
                sources=sorted(set(matched)),
            )
        else:
            digits_dec = Decision(
                run_id=q.run_id,
                page_hash=q.page_hash,
                arm=q.arm,
                request_id=q.request_id,
                status="REVIEW",
                value=None,
                reasons=["NO_DIGIT_MATCH"],
            )
        record("digits_only", digits_dec, gold)

    return counts


def compare_precision_decisions(fp16_decisions, bf16_decisions, *, max_diff=1):
    """Compare FP16 and BF16 final decisions by request_id (Builder A BF16 parity check)."""
    fp16_map = {d.request_id: d for d in fp16_decisions}
    bf16_map = {d.request_id: d for d in bf16_decisions}
    if len(fp16_map) != len(fp16_decisions) or len(bf16_map) != len(bf16_decisions):
        raise ValueError("duplicate request_id in precision comparison")
    if fp16_map.keys() != bf16_map.keys():
        raise ValueError("request_id mismatch between FP16 and BF16 decisions")
    diff_ids = sorted(
        rid
        for rid in fp16_map
        if (fp16_map[rid].status, fp16_map[rid].value)
        != (bf16_map[rid].status, bf16_map[rid].value)
    )
    return dict(
        total=len(fp16_map),
        diffs=len(diff_ids),
        diff_ids=diff_ids,
        passed=len(diff_ids) <= max_diff,
    )


def family_stats(baseline_rows, arm_rows, *, seed=7301, n_boot=10000):
    """Compute family-level counts, t-interval, enrichment, exact bound, LOO, and bootstrap."""
    import numpy as np
    from scipy import stats

    base_map = {r["request_id"]: r for r in baseline_rows}
    arm_map = {r["request_id"]: r for r in arm_rows}
    if len(base_map) != len(baseline_rows) or len(arm_map) != len(arm_rows):
        raise ValueError("duplicate request_id")
    if base_map.keys() != arm_map.keys():
        raise ValueError("request_id mismatch")

    families = {}
    for rid, b in base_map.items():
        a = arm_map[rid]
        fam = b.get("family_id") or b.get("parent_id") or "default"
        families.setdefault(fam, []).append((b, a))

    counts = dict(
        correct=sum(bool(a["correct"]) for a in arm_rows),
        wrong=sum(a["status"] == "ACCEPT" and not a["correct"] for a in arm_rows),
        review=sum(a["status"] == "REVIEW" for a in arm_rows),
        abstain=sum(a["status"] == "ABSTAIN" for a in arm_rows),
        wrong_blocked=sum(
            (b["status"] == "ACCEPT" and not b["correct"]) and a["status"] != "ACCEPT"
            for b, a in ((base_map[k], arm_map[k]) for k in base_map)
        ),
        correct_lost=sum(
            bool(b["correct"]) and not bool(a["correct"])
            for b, a in ((base_map[k], arm_map[k]) for k in base_map)
        ),
        correct_gained=sum(
            not bool(b["correct"]) and bool(a["correct"])
            for b, a in ((base_map[k], arm_map[k]) for k in base_map)
        ),
        families=len(families),
        families_with_blocks=sum(
            any((b["status"] == "ACCEPT" and not b["correct"]) and a["status"] != "ACCEPT" for b, a in pairs)
            for pairs in families.values()
        ),
        families_with_losses=sum(
            any(bool(b["correct"]) and not bool(a["correct"]) for b, a in pairs)
            for pairs in families.values()
        ),
    )

    fam_diffs = []
    enrichment_diffs = []
    for pairs in families.values():
        n = len(pairs)
        b_err = sum(b["status"] == "ACCEPT" and not b["correct"] for b, _ in pairs)
        a_err = sum(a["status"] == "ACCEPT" and not a["correct"] for _, a in pairs)
        fam_diffs.append(100.0 * (b_err - a_err) / n)
        withheld = [b for b, a in pairs if a["status"] != "ACCEPT"]
        accepted = [b for b, a in pairs if a["status"] == "ACCEPT"]
        if withheld and accepted:
            w_rate = sum(b["status"] == "ACCEPT" and not b["correct"] for b in withheld) / len(withheld)
            a_rate = sum(b["status"] == "ACCEPT" and not b["correct"] for b in accepted) / len(accepted)
            enrichment_diffs.append(w_rate - a_rate)

    arr = np.asarray(fam_diffs, dtype=float)
    mean_diff = float(arr.mean()) if len(arr) else 0.0
    if len(arr) >= 2 and float(arr.std(ddof=1)) > 0:
        se = float(arr.std(ddof=1)) / float(np.sqrt(len(arr)))
        half = float(stats.t.ppf(0.975, df=len(arr) - 1)) * se
        t_interval = [mean_diff - half, mean_diff + half]
    else:
        t_interval = [mean_diff, mean_diff]

    n_accepted = counts["correct"] + counts["wrong"]
    exact_upper_95 = (1.0 - 0.05 ** (1.0 / n_accepted)) if counts["wrong"] == 0 and n_accepted > 0 else None
    loo = (
        [
            float(np.delete(arr, i).mean())
            for i in range(len(arr))
        ]
        if len(arr) >= 2
        else [mean_diff]
    )
    loo_range = [min(loo), max(loo)]

    rng = np.random.default_rng(seed)
    boot_means = [
        float(arr[rng.integers(0, len(arr), size=len(arr))].mean())
        for _ in range(n_boot)
    ] if len(arr) else [0.0]
    lo, hi = float(np.percentile(boot_means, 2.5)), float(np.percentile(boot_means, 97.5))
    if lo == hi:
        lo, hi = lo - 1e-6, hi + 1e-6

    return dict(
        counts=counts,
        wrong_per_100_diff=mean_diff,
        t_interval=t_interval,
        enrichment_mean=(sum(enrichment_diffs) / len(enrichment_diffs)) if enrichment_diffs else None,
        exact_upper_95=exact_upper_95,
        loo_range=loo_range,
        bootstrap_ci=[lo, hi],
    )


def _svg_bar_chart(title, items, *, y_label):
    width, height = 560, 280
    bars = []
    n = max(1, len(items))
    bar_w = max(16, min(48, (width - 80) // n - 8))
    for i, (label, val) in enumerate(items):
        x = 50 + i * (bar_w + 10)
        h = int(max(2, min(180, float(val) * 180)))
        y = 220 - h
        bars.append(
            f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" fill="#1f6feb"/>'
            f'<text x="{x + bar_w / 2}" y="240" font-size="11" text-anchor="middle">{label}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
        f'<text x="20" y="24" font-size="14" font-weight="700">{title} ({y_label})</text>'
        + "".join(bars)
        + "</svg>"
    )


def write_evaluation_bundle(
    out_dir,
    *,
    manifest,
    predictions,
    decisions,
    metrics_rows,
    slices_rows,
    paired_rows,
    failures_md,
    resources,
):
    """Write all 10 evaluate.py output files (§10.6) atomically."""
    import csv

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    atomic(out / "manifest.json", encode(manifest))
    atomic(
        out / "predictions.jsonl",
        ("\n".join(json.dumps(r, sort_keys=True) for r in predictions) + ("\n" if predictions else "")).encode("utf-8"),
    )
    atomic(
        out / "decisions.jsonl",
        ("\n".join(json.dumps(r, sort_keys=True) for r in decisions) + ("\n" if decisions else "")).encode("utf-8"),
    )

    for fname, rows in (
        ("metrics.csv", metrics_rows),
        ("slices.csv", slices_rows),
        ("paired.csv", paired_rows),
    ):
        fieldnames = list(rows[0].keys()) if rows else ["arm"]
        import io

        sio = io.StringIO()
        writer = csv.DictWriter(sio, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        atomic(out / fname, sio.getvalue().encode("utf-8"))

    rc_items = [(r["arm"], r.get("coverage") or 0.0) for r in metrics_rows]
    ar_items = [(r["arm"], r.get("accepted_accuracy") or 0.0) for r in metrics_rows]
    atomic(out / "risk_coverage.svg", _svg_bar_chart("Coverage by Arm", rc_items, y_label="coverage").encode("utf-8"))
    atomic(out / "accuracy_review.svg", _svg_bar_chart("Accepted Accuracy by Arm", ar_items, y_label="accuracy").encode("utf-8"))
    atomic(out / "failures.md", failures_md.encode("utf-8"))
    atomic(out / "resources.json", encode(resources))
    return out
