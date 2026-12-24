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
