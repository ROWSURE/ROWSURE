"""Score a completed, single-shard FinTabNetQA worker run locally."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from rowsure.amounts import generic_lookup  # noqa: E402
from rowsure.arms import run  # noqa: E402
from rowsure.contracts import Page, Read, Request  # noqa: E402
from rowsure.locate import RealWitness  # noqa: E402
from rowsure.runner import atomic, digest, encode  # noqa: E402
from scripts.prepare_fintabnetqa import GOLD, PRIVATE, PUBLIC, WORKER  # noqa: E402


def require(condition, message):
    if not condition:
        raise ValueError(message)


def index_reads(records, tasks):
    expected = {(t["request"]["request_id"], a): t["request"]
                for t in tasks for a in ("B0", "B1")}
    pairs = {}
    for record in records:
        r = Read.model_validate(record)
        key = r.request_id, r.arm
        require(key in expected and key not in pairs, f"Duplicate or unknown read {key}")
        q = expected[key]
        require(r.run_id == q["run_id"] and r.page_hash == q["page_hash"] and r.origin == "model"
                and r.prompt_id == ("direct" if r.arm == "B0" else "block_json"),
                f"Invalid read provenance for {key}")
        pairs[key] = r
    require(pairs.keys() == expected.keys(), "Missing reads")
    return pairs


def predictions(q, page, reads, witness, policy):
    results = {}
    for arm in ("B0", "B1", "S"):
        decision = run(q, page, reads, witness, arm, policy)
        results[arm] = decision.model_dump(include={"status", "value", "reasons"})
    a, b = results["B0"], results["B1"]
    agreed = (a["status"] == b["status"] == "ACCEPT"
              and generic_lookup(a["value"]) == generic_lookup(b["value"]))
    results["ask_twice"] = dict(status="ACCEPT" if agreed else "REVIEW",
                                value=a["value"] if agreed else None,
                                reasons=["AGREE" if agreed else "NO_AGREEMENT"])
    return results


def scores(outputs, labels):
    require(outputs.keys() == labels.keys(), "Item IDs differ from gold")
    counts = {arm: Counter() for arm in ("B0", "B1", "S", "ask_twice")}
    for uid, results in outputs.items():
        truth = generic_lookup(labels[uid]["printed"])
        require(truth is not None, f"Invalid printed reference for {uid}")
        for arm, counter in counts.items():
            result = results[arm]
            outcome = result["status"]
            if outcome == "ACCEPT":
                outcome = "RIGHT" if generic_lookup(result["value"]) == truth else "WRONG"
            counter[outcome] += 1
            result["outcome"] = outcome
    return {arm: {k: c[k] for k in ("RIGHT", "WRONG", "REVIEW", "ABSTAIN")}
            for arm, c in counts.items()}


def score_worker(raw, runtime, folder, tessdata):
    plan = json.loads((PUBLIC / "prerun.json").read_bytes())
    frozen = json.loads((ROOT / "freeze.json").read_bytes())
    settings = runtime["settings"]
    require(runtime["reads_sha256"] == digest(raw) and runtime["count"] == 80
            and (runtime["shard"], runtime["shards"]) == (0, 1)
            and runtime["mode"] == "fintabnetqa" and runtime["selected"] == 40
            and settings["tasks_sha256"] == plan["tasks_sha256"]
            and settings["commit"] == plan["frozen_commit"]
            and settings["revision"] == frozen["revision"]
            and settings["precision"] == "fp16" and settings["devices"] == ["Tesla T4"] * 2,
            "Expected the preregistered 80-read FP16 dual T4 run")
    policy = (ROOT / "configs/policy.yaml").read_bytes()
    require(digest(policy) == frozen["policy_sha256"], "Policy changed")
    policy = yaml.safe_load(policy)
    require(digest((tessdata / "eng.traineddata").read_bytes()) ==
            frozen["ocr"]["traineddata_sha256"]["eng"], "English OCR data changed")
    ocr = RealWitness(tessdata=tessdata)
    outputs = {}
    with ZipFile(folder / WORKER) as archive, TemporaryDirectory() as tmp:
        data = archive.read("tasks.json")
        require(digest(data) == plan["tasks_sha256"], "Worker tasks changed")
        tasks = json.loads(data)
        require(len(tasks) == 40 and [t["page"]["page_id"] for t in tasks] == plan["item_ids"],
                "Unexpected item IDs")
        pairs = index_reads(json.loads(raw), tasks)
        for i, task in enumerate(tasks):
            q = Request.model_validate(task["request"])
            page = Page.model_validate(task["page"])
            data = archive.read(page.image_path)
            require(digest(data) == page.page_hash == q.page_hash and q.page_id == page.page_id,
                    f"Image mismatch for {q.request_id}")
            path = Path(tmp) / f"{i}.jpg"
            path.write_bytes(data)
            page = page.model_copy(update={"image_path": str(path)})
            w = ocr.extract(page)
            require(w.status != "not_run", f"OCR unavailable for {q.request_id}")
            reads = {a: pairs[q.request_id, a] for a in ("B0", "B1")}
            outputs[q.page_id] = predictions(q, page, reads, w, policy)
    # Gold is opened only after the decisions have been made.
    gold = (folder / GOLD).read_bytes()
    require(digest(gold) == plan["labels_sha256"], "Private labels changed")
    counts = scores(outputs, json.loads(gold))
    return dict(reads_sha256=digest(raw), counts=counts, results=outputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reads", type=Path, help="Keep the returned run.json alongside reads.json")
    parser.add_argument("--tessdata", type=Path, default=ROOT / "private/tessdata")
    args = parser.parse_args()
    runtime = json.loads(args.reads.with_name("run.json").read_bytes())
    report = score_worker(args.reads.read_bytes(), runtime, PRIVATE, args.tessdata)
    output = PRIVATE / f"fintabnetqa-scores-{report['reads_sha256']}.json"
    atomic(output, encode(report))
    print("System      Right  Wrong  Review  Abstain")
    for arm, c in report["counts"].items():
        print(f"{arm:<10} {c['RIGHT']:>6} {c['WRONG']:>6} {c['REVIEW']:>7} {c['ABSTAIN']:>8}")
    print("O releases zero because question-only requests have no row label for OCR selection.")
    print("Private predictions and outcomes saved to", output)


if __name__ == "__main__":
    main()
