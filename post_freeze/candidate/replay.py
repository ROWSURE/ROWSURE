"""Run from repo root with python -B -m post_freeze.candidate.replay."""

import json
import csv
import time
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
# ruff: noqa: E402
from rowsure.arms import run
from rowsure.contracts import Page, Request, Read, Witness
from rowsure.runner import digest
from rowsure.adapters import amount
from rowsure.locate import RealWitness
from scripts.score_fintabnetqa import index_reads
from scripts.prepare_fintabnetqa import PRIVATE, PUBLIC, GOLD, WORKER
from .layout_v2 import Layout
from .verifier_v2 import Result, verify

DEST = ROOT / "release/post_freeze/candidate_dev"
DATA = ROOT / "private/phase3-worktree/private/phase3-local-repair-round2/bound-inputs.json"
TESS = ROOT / "private/tessdata"
ARMS = ("B0", "B1", "ask_twice", "O", "OCR2", "S", "A", "B")
FROZEN = json.loads((ROOT / "freeze.json").read_bytes())


def checked(path, sha):
    raw = path.read_bytes()
    if digest(raw) != sha:
        raise ValueError(f"Digest mismatch {path.name}")
    return raw


POLICY = yaml.safe_load(checked(ROOT / "configs/policy.yaml", FROZEN["policy_sha256"]))


def bench():
    plan = json.loads((PUBLIC / "prerun.json").read_bytes())
    meta = json.loads((PUBLIC / "run.json").read_bytes())
    reads = json.loads(checked(PRIVATE / "fintabnetqa-returned/reads.json", meta["reads_sha256"]))
    gold = json.loads(checked(PRIVATE / GOLD, plan["labels_sha256"]))
    with ZipFile(PRIVATE / WORKER) as archive, TemporaryDirectory() as tmp:
        raw = archive.read("tasks.json")
        if digest(raw) != plan["tasks_sha256"]:
            raise ValueError("Worker changed")
        tasks = json.loads(raw)
        pairs = index_reads(reads, tasks)
        for n, t in enumerate(tasks):
            q = Request(**t["request"])
            p = Page(**t["page"])
            file = Path(tmp) / f"{n}.jpg"
            file.write_bytes(archive.read(p.image_path))
            p = p.model_copy(update={"image_path": str(file)})
            w = RealWitness(tessdata=TESS).extract(p)
            if w.status == "not_run":
                raise RuntimeError("Local OCR unavailable")
            yield dict(
                split="follow-up",
                request=q.model_dump(),
                page=p.model_dump(),
                reads={a: pairs[q.request_id, a].model_dump() for a in ("B0", "B1")},
                witness=w.model_dump(),
                gold=dict(answerable=True, source_cell=[], value=gold[p.page_id]["printed"]),
            )


def decisions(q, p, w, reads, layout):
    result = {}
    for a in ("B0", "B1", "O", "S"):
        d = run(q, p, reads, w, a, POLICY)
        result[a] = Result(d.status, "+".join(d.reasons), d.value, "|".join(d.sources) or None)
    x, y = result["B0"], result["B1"]
    agree = x.status == y.status == "ACCEPT" and amount(q.adapter, x.value) == amount(
        q.adapter, y.value
    )
    result["ask_twice"] = Result("ACCEPT", "AGREE", x.value) if agree else Result(reason="DISAGREE")
    result["OCR2"], result["A"], result["B"] = verify(q, layout, reads["B1"])
    return result


def score(q, gold, out):
    expected = {q.page_id + "/" + a.split("/", 1)[1] for a in gold["source_cell"]}
    rows = {}
    for arm, d in out.items():
        accepted = d.status == "ACCEPT"
        v = amount(q.adapter, d.value)
        correct = (
            accepted
            and gold["answerable"]
            and v is not None
            and v == amount(q.adapter, gold["value"])
        )
        source = None
        if accepted and arm not in ("B0", "B1", "ask_twice") and (expected or q.mode != "question"):
            source = set((d.source or "").split("|")) == expected
        ok = correct and source is not False
        rows[arm] = dict(
            status=d.status,
            reason=d.reason,
            amount_ok=correct,
            source_ok=source,
            correct=ok,
            wrong=accepted and not ok,
            wrong_prediction=d.value if accepted and not ok and v is not None else None,
            false_absence=d.status == "ABSTAIN" and gold["answerable"],
            source=d.source if source is not None else None,
            box=d.bounds,
        )
    return rows


def ratio(a, b):
    return round(a / b, 6) if b else None


def summarize(records):
    metrics = {}
    for a in ARMS:
        group = [r["systems"][a] for r in records]
        n = len(group)
        counts = Counter(x["status"] for x in group)
        acc, r, z = [counts[k] for k in ("ACCEPT", "REVIEW", "ABSTAIN")]
        assert n == acc + r + z
        w = sum(x["wrong"] for x in group)
        sources = [x["source_ok"] for x in group if x["source_ok"] is not None]

        def ids(predicate):
            return [v["id"] for v in records if predicate(v["systems"][a], v["systems"]["S"])]

        gains = ids(lambda x, s: x["correct"] and not s["correct"])
        lost = ids(lambda x, s: s["correct"] and not x["correct"])
        metrics[a] = dict(
            N=n,
            A=acc,
            W=w,
            R=r,
            Z=z,
            coverage=ratio(acc, n),
            accuracy=ratio(acc - w, acc),
            wrong_accepted=ratio(w, acc),
            wrong_total=ratio(w, n),
            review=ratio(r, n),
            abstain=ratio(z, n),
            amount_correct=sum(x["amount_ok"] for x in group),
            source_correct=sum(sources) if sources else None,
            verified_correct=sum(x["correct"] and x["source_ok"] is True for x in group),
            source_n=len(sources),
            source_accuracy=ratio(sum(sources), len(sources)),
            answerable=sum(v["answerable"] for v in records),
            correct_share_answerable=ratio(acc - w, sum(v["answerable"] for v in records)),
            false_absences=sum(x["false_absence"] for x in group),
            recovered=gains,
            lost=lost,
            wrong_ids=ids(lambda x, s: x["wrong"]),
            both_wrong=ids(lambda x, s: x["wrong"] and s["wrong"]),
            both_correct=len(ids(lambda x, s: x["correct"] and s["correct"])),
            both_held=len(ids(lambda x, s: x["status"] != "ACCEPT" and s["status"] != "ACCEPT")),
            correct_B1_held=sum(
                v["systems"]["B1"]["correct"] and v["systems"][a]["status"] != "ACCEPT"
                for v in records
            ),
            zero_error_upper95=round(1 - 0.05 ** (1 / acc), 5) if acc and not w else None,
        )
    return metrics


def paired(records):
    def outcome(x):
        return "right" if x["correct"] else "wrong" if x["wrong"] else "held"

    pairs = {}
    for i, left in enumerate(ARMS):
        for right in ARMS[i + 1 :]:
            pairs[f"{left} vs {right}"] = dict(
                Counter(
                    outcome(row["systems"][left]) + "/" + outcome(row["systems"][right])
                    for row in records
                )
            )
    return pairs


def evaluate(data):
    records = defaultdict(list)
    last = None
    for i in data:
        q, p, w = Request(**i["request"]), Page(**i["page"]), Witness(**i["witness"])
        reads = {k: Read(**x) for k, x in i["reads"].items()}
        start = time.perf_counter()
        if last != p.page_hash:
            layout = Layout(p, w, TESS)
            last = p.page_hash
        out = decisions(q, p, w, reads, layout)
        elapsed = time.perf_counter() - start
        a, b = out["A"], out["B"]
        nested = a.status != "ACCEPT" or (
            b.status == "ACCEPT" and (a.value, a.source, a.bounds) == (b.value, b.source, b.bounds)
        )
        records[i["split"]].append(
            dict(
                id=q.request_id,
                answerable=i["gold"]["answerable"],
                local_seconds=round(elapsed, 4),
                deskew_degrees=layout.angle,
                nested=nested,
                systems=score(q, i["gold"], out),
            )
        )
    return records


def uncertainty(rows):
    from urllib.parse import urlsplit

    links = json.loads((ROOT / "release/replay/calibration.json").read_bytes())
    org = {r["request_id"]: ".".join(urlsplit(r["url"]).hostname.split(".")[-3:]) for r in links}
    clusters = defaultdict(list)
    for r in rows:
        clusters[org[r["id"]]].append(r)
    rng = np.random.default_rng(7301)
    ids = rng.integers(len(clusters), size=(10000, len(clusters)))
    results = {}
    for arm in ("OCR2", "A", "B"):
        groups = np.array(
            [
                [
                    sum(
                        int(r["systems"][arm]["correct"]) - int(r["systems"]["S"]["correct"])
                        for r in group
                    ),
                    len(group),
                ]
                for group in clusters.values()
            ]
        )
        sums = groups[ids].sum(1)
        loo = groups.sum(0) - groups
        results[arm] = dict(
            delta_vs_S_95=np.quantile(sums[:, 0] / sums[:, 1], [0.025, 0.975]).tolist(),
            leave_one_out_delta=(loo[:, 0] / loo[:, 1]).tolist(),
        )
    return dict(institution_domains=len(clusters), paired=results)


def main():
    checked(TESS / "eng.traineddata", FROZEN["ocr"]["traineddata_sha256"]["eng"])
    dev = json.loads(checked(DATA, FROZEN["manifests"]["e1_items"]))
    records = evaluate(dev)
    if "--dev-only" not in sys.argv:
        records.update(evaluate(bench()))
        with (PUBLIC / "predictions.csv").open(encoding="utf8", newline="") as stream:
            saved = {(r["id"], r["arm"]): r["score"] for r in csv.DictReader(stream)}
        for row in records["follow-up"]:
            for a in ("B0", "B1", "S", "ask_twice"):
                result = row["systems"][a]
                outcome = (
                    "RIGHT"
                    if result["correct"]
                    else "WRONG"
                    if result["wrong"]
                    else result["status"]
                )
                assert outcome == saved[row["id"].removeprefix("fintabnetqa-"), a]
    DEST.mkdir(exist_ok=True, parents=True)
    summary = {}
    for name, rows in records.items():
        assert len(rows) == {"pilot": 48, "calibration": 87, "follow-up": 40}[name]
        summary[name] = summarize(rows)
        for arm, m in summary[name].items():
            print(
                name,
                arm,
                *[m[k] for k in ("A", "W", "R", "Z", "false_absences")],
                len(m["recovered"]),
                len(m["lost"]),
            )
        (DEST / f"{name}.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")
    summary["nested_and_unchanged"] = all(r["nested"] for group in records.values() for r in group)
    summary["pairs"] = {name: paired(rows) for name, rows in records.items()}
    summary["calibration_uncertainty"] = uncertainty(records["calibration"])
    summary["selection"] = {}
    for a in ("A", "B"):
        points = [summary[k][a] for k in ("pilot", "calibration")]
        summary["selection"][a] = dict(
            safety=all(not x["W"] and not x["false_absences"] for x in points),
            verified_gain=sum(x["verified_correct"] for x in points)
            - sum(summary[k]["S"]["verified_correct"] for k in ("pilot", "calibration")),
        )
    summary["run"] = dict(
        base=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        manifests=FROZEN["manifests"]["e1_items"],
        ocr=FROZEN["ocr"]["traineddata_sha256"]["eng"],
        model=FROZEN["revision"],
        gpu_calls=0,
        ocr_language="eng",
        source_sha256={p.name: digest(p.read_bytes()) for p in Path(__file__).parent.glob("*.py")},
        benchmark_reads=json.loads((PUBLIC / "run.json").read_bytes())["reads_sha256"],
    )
    (DEST / "metrics.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
