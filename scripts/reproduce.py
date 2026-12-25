"""CPU replay of frozen decisions. Supply --reads to compare a new Route D run."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import evaluate  # noqa: E402
from rowsure.arms import ARMS, replay  # noqa: E402
from rowsure.contracts import Gold, Page, Request  # noqa: E402
from rowsure.freeze import seal_gold  # noqa: E402
from rowsure.runner import digest, encode  # noqa: E402

RELEASE = ROOT / "release"


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bundle(split, freeze):
    folder = RELEASE / "replay" / split
    items = read(folder / "blind-replay-input.json")
    tasks = folder / "tasks.json"
    gold = folder / "gold.json"
    locks = freeze["manifests"]
    if split == "phase4":
        manifest = folder / "manifest.json"
        require(digest(manifest.read_bytes()) == locks["synthetic_set"], "Manifest changed")
        require(digest(tasks.read_bytes()) == locks["synthetic_tasks"], "Tasks changed")
        require(seal_gold(read(gold)) == dict(count=120, sha256=freeze["gold_sha256"]), "Gold changed")
        expected = read(RELEASE / "phase4/statistics.json")["lock"]["reads_sha256"]
    else:
        require(len(items) == 48 and digest(gold.read_bytes()) == locks["pilot_gold"], "Pilot gold changed")
        expected = locks["pilot_reads"]
    reads = [i["reads"][a] for i in items for a in ("B0", "B1")]
    require(digest(encode(reads)) == expected, "Saved Patram reads changed")
    labels = {g["request_id"]: g for g in read(gold)}
    for item, task in zip(items, read(tasks), strict=True):
        uid = item["request"]["request_id"]
        require(item["gold"] == labels[uid] and all(item[k] == task[k] for k in ("page", "request")),
                f"Replay input changed for {uid}")
        path = item["page"]["image_path"]
        require(path == f"pages/{uid}.png" and digest((folder / path).read_bytes()) ==
                item["page"]["page_hash"] == item["request"]["page_hash"] ==
                item["witness"]["page_hash"] == labels[uid]["page_hash"], f"Page mismatch for {uid}")
    return items


def replace_reads(items, path):
    raw = path.read_bytes()
    run = path.with_name("run.json")
    metadata = read(run) if run.exists() else {}
    if "reads_sha256" in metadata:
        require(digest(raw) == metadata["reads_sha256"], "run.json does not match reads")
    print("Runtime", json.dumps(metadata, sort_keys=True) if metadata else "PENDING")
    rows = json.loads(raw)
    require(len(rows) in (40, 240), "Expected 20 or 120 complete pairs")
    subset = items[:len(rows) // 2]
    pairs = {(r["request_id"], r["arm"]): r for r in rows}
    expected = {(i["request"]["request_id"], a) for i in subset for a in ("B0", "B1")}
    require(pairs.keys() == expected, "Expected unique pairs in the fixed first 20 or full 120")
    for item in subset:
        uid = item["request"]["request_id"]
        for arm, old in item["reads"].items():
            new = pairs[uid, arm]
            fields = ("status", "primary", "cells", "raw_text", "fault", "hit_cap")
            for field in fields:
                if old.get(field) != new.get(field):
                    print("Changed read", uid, arm, field, repr(old.get(field)), "->", repr(new.get(field)))
            item["reads"][arm] = new
    return subset


def benchmark():
    folder = RELEASE / "post_freeze/fintabnetqa"
    ids = read(folder / "prerun.json")["item_ids"]
    arms = ("B0", "B1", "S", "ask_twice")
    with (folder / "predictions.csv").open(encoding="utf8") as stream:
        records = list(csv.DictReader(stream))
    expected = {(uid, arm) for uid in ids for arm in arms}
    require(len(records) == len(expected) == 160 and
            {(r["id"], r["arm"]) for r in records} == expected, "Benchmark inventory mismatch")
    with (folder / "metrics.csv").open(encoding="utf8") as stream:
        totals = {r["arm"]: r for r in csv.DictReader(stream)}
    print("FinTabNetQA | 40 questions | saved outcomes")
    print("System      Right  Wrong  Review  Abstain")
    for arm in arms:
        counts = Counter(r["score"] for r in records if r["arm"] == arm)
        values = [counts[k] for k in ("RIGHT", "WRONG", "REVIEW", "ABSTAIN")]
        require(sum(values) == 40 and values == [int(totals[arm][k]) for k in
                ("right", "wrong", "review", "abstain")], "Benchmark totals differ")
        print(f"{arm:<10} {values[0]:>6} {values[1]:>6} {values[2]:>7} {values[3]:>8}")
    print("O releases 0 because question-only requests lack the row label for OCR selection.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["phase4", "pilot"], default="phase4")
    parser.add_argument("--all", action="store_true", help="Display all eight arms")
    parser.add_argument("--reads", type=Path, help="Fresh Phase 4 reads with optional sibling run.json")
    parser.add_argument("--benchmark", action="store_true", help="Check saved FinTabNetQA outcomes")
    args = parser.parse_args()
    if args.benchmark:
        return benchmark()
    args = parser.parse_args()
    freeze = read(ROOT / "freeze.json")
    items = bundle(args.split, freeze)
    policy = (ROOT / "configs/policy.yaml").read_bytes()
    require(digest(policy) == freeze["policy_sha256"], "Policy changed")
    policy = yaml.safe_load(policy)
    if args.reads:
        if args.split != "phase4":
            parser.error("--reads is for Phase 4")
        items = replace_reads(items, args.reads)

    with TemporaryDirectory() as tmp:
        summary = evaluate.run_evaluation(mode="replay", config_path=ROOT / "configs/experiments.yaml",
                                          split=args.split, seed=freeze["seed"],
                                          out_dir=Path(tmp), items=items)
    own = items[0]["request"]["arm"]
    print(args.split, own, json.dumps(summary, sort_keys=True))

    # The evaluator emits values only for the request's own arm. Replay the
    # same records through its frozen arm functions to verify every value.
    requests, gold = [], []
    decisions = {a: [] for a in ARMS}
    for i in items:
        q = Request.model_validate(i["request"])
        requests.append(q)
        gold.append(Gold.model_validate(i["gold"]))
        for a, d in replay(q, Page.model_validate(i["page"]), i["reads"], i["witness"], policy).items():
            decisions[a].append(d)
    print("Arm  Right  Wrong  Review  Abstain")
    for a in ARMS if args.all else ("B0", "B1", "O", "S"):
        m = evaluate.score(decisions[a], gold, requests)
        print(f"{a:<3} {m['C']:>6} {m['W']:>6} {m['R']:>7} {m['Z']:>8}")
    if args.split == "pilot":
        return 0

    with (RELEASE / "phase4/traces.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    traces = {(r["id"], r["arm"]): r for r in rows}
    require(len(rows) == len(traces) == 960, "Expected 960 distinct trace rows")
    changes = 0
    for arm, group in decisions.items():
        for d in group:
            ref = traces[d.request_id, arm]
            before = (ref["status"], ref["value"] or None)
            after = (d.status, d.value)
            if before != after:
                print("Changed decision", d.request_id, arm, before, "->", after)
                changes += 1
            if args.reads and ref["reason"] != "|".join(d.reasons):
                print("Changed reason", d.request_id, arm, ref["reason"], "->", d.reasons)
            if args.reads and ref["sources"] != "|".join(d.sources):
                print("Changed sources", d.request_id, arm, ref["sources"], "->", d.sources)
    total = len(items) * len(ARMS)
    print(f"{total - changes}/{total} status and value pairs match traces.csv")
    return int(changes > 0)


if __name__ == "__main__":
    sys.exit(main())
