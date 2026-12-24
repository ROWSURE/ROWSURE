"""Reproduce a development-only scorecard from a private, sealed Phase 2 return."""

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rowsure import metrics
from rowsure.adapters import key
from rowsure.amounts import campus_fee
from rowsure.arms import ARMS
from rowsure.runner import digest, encode
from rowsure.reader import parse_structured
from scripts.handoff import audit, unpack


def load(path):
    return json.loads(path.read_bytes())


def shape(r):
    if r.fault:
        return "fault"
    if r.primary is None:
        return "null"
    if campus_fee(r.primary) is not None:
        return "amount"
    if key(r.primary) == key(r.column):
        return "column"
    if key(r.primary) == key(r.row):
        return "row"
    return "other"


def inspect_read(r):
    # Validate against saved text, including the failed response. Never repair a read.
    if r.arm == "B0":
        if r.status == "ok" and (r.raw_text or "").strip() != r.primary:
            raise ValueError("Direct answer differs from raw response")
        return
    if r.fault and r.fault.code != "PARSE_FAULT":
        return
    try:
        obj, fence = parse_structured(r.raw_text, hit_cap=bool(r.hit_cap))
    except ValueError:
        if not r.fault:
            raise
        return
    if (
        r.fault
        or fence != r.fence_stripped
        or any(
            getattr(r, k) != obj.get(k)
            for k in ("status", "title", "column", "row", "primary", "cells", "currency", "basis")
        )
    ):
        raise ValueError("Structured read differs from saved text")


def agreement(q, r, ocr):
    """Post-hoc intersection diagnostic only. No output for deployment."""
    if (
        q.mode != "specific"
        or q.adapter != "campus_fee"
        or q.is_table_crop
        or not q.column
        or r.status != "ok"
        or r.fault
        or r.hit_cap
        or r.request_id != q.request_id
        or r.page_hash != q.page_hash
        or r.run_id != q.run_id
        or ocr["status"] != "ACCEPT"
        or len(ocr["sources"]) != 1
    ):
        return False
    v = campus_fee(r.primary)
    if v is None or v != campus_fee(ocr["value"]):
        return False
    if r.arm == "B0":
        return True
    return (
        r.arm == "B1"
        and len(r.cells) == 1
        and not r.cells[0].note
        and not r.cells[0].sign
        and not r.cells[0].scale_text
        and key(r.cells[0].column) == key(q.column)
        and campus_fee(r.cells[0].raw) == v
        and all(
            key(x) == key(y)
            for x, y in (
                (r.title, q.table_title),
                (r.row, q.row),
                (r.column, q.column),
                (r.currency, q.currency),
                (r.basis, q.basis),
            )
        )
    )


def tally(rows):
    return {
        a: dict(
            accepted=sum(x[a]["status"] == "ACCEPT" for x in rows),
            correct=sum(x[a]["correct"] for x in rows),
            wrong=sum(x[a]["status"] == "ACCEPT" and not x[a]["correct"] for x in rows),
            review=sum(x[a]["status"] == "REVIEW" for x in rows),
            abstain=sum(x[a]["status"] == "ABSTAIN" for x in rows),
        )
        for a in ARMS
    }


def analyse(root, ocr, result):
    work = audit(root, ocr)
    protocol = load(root / "protocol.json")
    if (
        protocol.get("human_adjudication") is not False
        or digest((root / "review/locked.json").read_bytes()) != protocol["seal"]
        or digest(ocr.read_bytes()) != protocol["ocr_sha256"]
        or digest((root / "worker.zip").read_bytes()) != protocol["worker_sha256"]
    ):
        raise ValueError("Wrong development inputs")
    with ZipFile(root / "worker.zip") as worker:
        if worker.read("lock.sha256").decode() != protocol["seal"]:
            raise ValueError("Wrong worker seal")
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        records = unpack(result, folder, root)
        for r in records:
            inspect_read(r)
        metrics.freeze(root, folder, ocr, folder)
        frozen = (folder / "predictions.json").read_bytes()
        p = json.loads(frozen)
        for filename, content in [
            ("predictions.json", frozen),
            ("return.sha256", digest(result.read_bytes()).encode()),
        ]:
            if content != (root / "results" / filename).read_bytes():
                raise ValueError("Replay differs from original " + filename)
        by = {(r.request_id, r.arm): r for r in records}
        extra = {}
        for item in p["predictions"]:
            uid = item["id"]
            extra[uid] = {
                a: agreement(work[uid][0], by[uid, a], item["decisions"]["O"]) for a in ("B0", "B1")
            }
        # Join the reference only after computing all selection masks.
        scored = metrics.score(root, folder)
        ledger = load(folder / "ledger.json")
        if (
            ledger != load(root / "results/ledger.json")
            or scored["arms"] != load(root / "results/summary.json")["arms"]
        ):
            raise ValueError("Score drift")
    for s in scored["arms"].values():
        if not math.isclose(s["coverage"], s["correct_yield"] + s["silent_errors"]):
            raise ValueError("Broken coverage identity")
    manifests = {x["id"]: x for x in load(root / "manifest.json")}
    selected = {}
    for a in ("B0", "B1"):
        chosen = [x for x in ledger if extra[x[a]["id"]][a]]
        selected[a + "_and_O"] = dict(
            accepted=len(chosen),
            correct_source_and_value=sum(x[a]["correct"] and x["O"]["source_ok"] for x in chosen),
            wrong=sum(not x[a]["correct"] for x in chosen),
        )
    errors = []
    for x in ledger:
        for a in ARMS:
            m = x[a]
            if m["status"] == "ACCEPT" and not m["correct"]:
                errors.append(dict(arm=a, **m))
    b1 = [r for r in records if r.arm == "B1"]
    summary = dict(
        scope="Exploratory only. Automated reference resolution. No third reader.",
        pages=len(work),
        parents=len({v["parent_id"] for v in manifests.values()}),
        records=len(records),
        answerable=sum(x["F"]["answerable"] for x in ledger),
        scores=tally(ledger),
        first_review_reasons={
            a: Counter(x[a]["reasons"][0] for x in ledger if x[a]["status"] == "REVIEW")
            for a in ARMS
        },
        primary=Counter(shape(r) for r in b1),
        structured_cell_counts=Counter(len(r.cells) for r in b1 if not r.fault),
        output_tokens={
            a: sum(r.n_out_tokens or 0 for r in records if r.arm == a) for a in ("B0", "B1")
        },
        lost=scored["direct_correct_lost"],
        gained=sum(x["B1"]["correct"] and not x["B0"]["correct"] for x in ledger),
        seconds={
            a: round(sum(r.elapsed_seconds or 0 for r in records if r.arm == a), 3)
            for a in ("B0", "B1")
        },
        families={
            family: tally([x for x in ledger if manifests[x["F"]["id"]]["family_id"] == family])
            for family in sorted({v["family_id"] for v in manifests.values()})
        },
        wrong_on_missing=Counter(x["arm"] for x in errors if not x["answerable"]),
        gate=scored["gate"],
        post_hoc_only=selected,
    )
    return summary, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("private/development-run"))
    parser.add_argument("--ocr", type=Path, default=Path("private/main-linux-fast/witnesses.json"))
    args = parser.parse_args()
    results = args.root / "results"
    summary, errors = analyse(args.root, args.ocr, results / "RowSure-Results.zip")
    for name, data in [("audit.json", summary), ("wrong-releases.json", errors)]:
        payload = json.dumps(data, indent=2, allow_nan=False).encode()
        path = results / name
        if not path.exists():
            with path.open("xb") as f:
                f.write(payload)
        if path.read_bytes() != payload:
            raise ValueError("Previous audit differs")
    print(
        encode(
            {k: v for k, v in summary.items() if k not in ("families", "first_review_reasons")}
        ).decode()
    )
    for family, scores in summary["families"].items():
        print(family, [(a, scores[a]["correct"], scores[a]["wrong"]) for a in ("B0", "B1", "O")])
