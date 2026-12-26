"""Score a private Kaggle return without publishing any labels, images or model text."""

import argparse
import csv
import io
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path
from statistics import mean

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
# ruff: noqa: E402
from post_freeze.candidate.replay import Layout, POLICY, TESS, decisions
from post_freeze.fresh_holdout.prepare_fresh_holdout import (
    LOCK,
    PRIVATE,
    PUBLIC,
    TRAPS,
    WORKER,
    require,
    rows,
    sha,
    worker_id,
)
from rowsure.amounts import campus_fee
from rowsure.contracts import Page, Request
from rowsure.locate import RealWitness
from rowsure.patram import MODEL_ID, REVISION
from rowsure.runner import atomic
from scripts.score_fintabnetqa import index_reads

ARMS = {
    "B0": "B0",
    "B1": "B1",
    "Ask twice": "ask_twice",
    "Frozen O": "O",
    "Improved OCR": "OCR2",
    "Frozen S": "S",
    "Candidate B": "B",
}


def load_run(path):
    lock = json.loads(LOCK.read_bytes())
    hashes = lock["sha256"]
    for name, expected in hashes.items():
        require(sha((PRIVATE / name).read_bytes()) == expected, "Private digest mismatch: " + name)
    for image in lock["images"]:
        require(
            sha((PRIVATE / "images" / image["filename"]).read_bytes()) == image["sha256"],
            "PNG mismatch",
        )
    tasks = [json.loads(line) for line in (PRIVATE / "requests.jsonl").read_bytes().splitlines()]
    gold = {worker_id(r): r for r in rows((PRIVATE / "gold_labels.csv").read_bytes())}
    require(
        len(tasks) == len(gold) == 90 and {t["request_id"] for t in tasks} == gold.keys(),
        "Bad join",
    )
    with zipfile.ZipFile(path) as z:
        require(
            sorted(z.namelist()) == ["raw_reads.jsonl", "run_meta.json"], "Unexpected return files"
        )
        meta = json.loads(z.read("run_meta.json"))
        raw = z.read("raw_reads.jsonl")
    expected = dict(
        input_sha256=hashes[WORKER],
        requests_sha256=hashes["requests.jsonl"],
        raw_sha256=sha(raw),
        model=MODEL_ID,
        revision=REVISION,
        precision="fp16",
        calls=180,
        devices=["Tesla T4"] * 2,
        commit="718f17fd810229644d90fcd6902eec8453e6788c",
    )
    for k, v in expected.items():
        require(meta.get(k) == v, "Kaggle metadata mismatch: " + k)
    require(meta.get("do_sample") is False and POLICY["allow_common"] is False, "Unexpected policy")
    pairs = index_reads([json.loads(line) for line in raw.splitlines()], tasks)
    require(all(r.elapsed_seconds is not None for r in pairs.values()), "Missing call timing")
    return tasks, gold, pairs, hashes[WORKER]


def evaluate(tasks, gold, pairs):
    config = yaml.safe_load((ROOT / "configs/scope.yaml").read_bytes())
    require(
        sha((TESS / "eng.traineddata").read_bytes()) == config["ocr"]["traineddata_sha256"]["eng"],
        "OCR digest mismatch",
    )
    engine = RealWitness(tessdata=TESS)
    last = None
    for task in sorted(tasks, key=lambda t: t["image_file"]):
        q = Request.model_validate(task["request"])
        if last != q.page_id:
            p = Page.model_validate(task["page"]).model_copy(
                update={"image_path": str(PRIVATE / task["image_file"])}
            )
            witness = engine.extract(p)
            require(witness.status != "not_run", "OCR unavailable")
            layout = Layout(p, witness, TESS)
            last = q.page_id
        reads = {a: pairs[q.request_id, a] for a in ("B0", "B1")}
        out = decisions(q, p, witness, reads, layout)
        label = gold[q.request_id]
        require(q.page_id == label["page_id"], "Page mismatch")
        kind = "answerable" if label["answerable"] == "yes" else label["trap_type"]
        for name, key in ARMS.items():
            d = out[key]
            if d.status == "ACCEPT":
                right = kind == "answerable" and campus_fee(d.value) == campus_fee(
                    label["gold_amount"]
                )
                outcome = "right" if right else "wrong"
            else:
                outcome = {"REVIEW": "review", "ABSTAIN": "abstain"}[d.status]
            yield name, task["institution_id"], kind, outcome


def metrics(records):
    counts = Counter(x[3] for x in records)
    n = len(records)
    accepted = counts["right"] + counts["wrong"]
    traps = [x for x in records if x[2] != "answerable"]
    missed = sum(x[3] == "wrong" for x in traps)
    return dict(
        n=n,
        right=counts["right"],
        wrong=counts["wrong"],
        review=counts["review"],
        abstain=counts["abstain"],
        accepted_accuracy=counts["right"] / accepted if accepted else None,
        coverage=accepted / n,
        traps=len(traps),
        trap_wrong_accepts=missed,
        trap_catch_rate=(len(traps) - missed) / len(traps) if traps else None,
    )


def summarize(records):
    institutions = sorted({x[1] for x in records})
    by_inst = {i: metrics([x for x in records if x[1] == i]) for i in institutions}
    macro = {}
    for k in next(iter(by_inst.values())):
        values = [v[k] for v in by_inst.values() if v[k] is not None]
        macro[k] = mean(values) if values else None
    macro["institutions_with_accepts"] = sum(
        v["accepted_accuracy"] is not None for v in by_inst.values()
    )
    slices = {k: metrics([x for x in records if x[2] == k]) for k in ("answerable", *TRAPS)}
    slices["traps"] = metrics([x for x in records if x[2] != "answerable"])
    return {"overall": metrics(records), "institution_mean": macro, **by_inst, **slices}


def score(path, out=PUBLIC):
    tasks, gold, pairs, digest = load_run(path)
    events = list(evaluate(tasks, gold, pairs))
    arms = {name: summarize([x for x in events if x[0] == name]) for name in ARMS}
    report = dict(
        input_sha256=digest,
        verified_against_prerun_lock=True,
        reader_faults=sum(bool(r.fault) for r in pairs.values()),
        scoring="Right requires an answerable request and matching normalized INR amount. Every accepted trap is wrong. Review and abstain catch traps. Institution means weight each institution equally. Undefined accepted accuracy is null and excluded from its mean.",
        arms=arms,
    )
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(
        stream, fieldnames=["arm", "group", *arms["B0"]["institution_mean"]], lineterminator="\n"
    )
    writer.writeheader()
    for arm, groups in arms.items():
        for group, values in groups.items():
            writer.writerow(dict(arm=arm, group=group, **values))
    atomic(out / "fresh_holdout_summary.csv", stream.getvalue().encode())
    atomic(out / "fresh_holdout_results.json", (json.dumps(report, indent=2) + "\n").encode())
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kaggle-zip", type=Path, required=True)
    score(parser.parse_args().kaggle_zip)
