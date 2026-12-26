"""Build static evidence from saved public replays. No image or model inference."""

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "src"))
from rowsure.arms import run  # noqa: E402
from rowsure.contracts import Page, Request  # noqa: E402

PIN = "718f17fd810229644d90fcd6902eec8453e6788c"
POST = "release/post_freeze/"
TRUST = POST + "trust_signals/summary.json"
FIN = POST + "fintabnetqa/metrics.csv"
NOTICE = POST + "notice_check/results.json"
CANDIDATE_METRICS = POST + "candidate_dev/metrics.json"
CANDIDATE_NOTICE = POST + "candidate_dev/notice_checks.json"
TWO_YEARS_PNG = POST + "candidate_dev/two-years.png"
MULTI_SUMMARY = POST + "multilingual/summary.json"
RERUN = POST + "phase4-rerun/differences.json"
HOLDOUT = POST + "fresh_holdout_results.json"
LOCK = POST + "fresh_holdout_prerun_lock.json"
REPORT = POST + "fresh_holdout_report.md"
TRACE = "release/phase4/traces.csv"
FAULT = "release/phase4/injected-faults.json"
ARMS = "artifacts/phase3/arm-metrics.csv"
FIELDS = ("right", "wrong", "review", "abstain")
HERO = "614bbe1ac3cc8fcc7a91"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def frozen():
    def git(*args):
        return subprocess.check_output(["git", *args])

    assert git("rev-parse", "freeze-v1-r2^{commit}").decode().strip() == PIN
    # Read all blobs at once, preserving byte-for-byte Git line endings.
    import io
    import tarfile

    archive = git("archive", PIN, "src/rowsure")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for entry in tar:
            if entry.name.endswith(".py"):
                data = tar.extractfile(entry).read()
                assert digest(Path(entry.name).read_bytes()) == digest(data), entry.name
                yield "py/" + entry.name[4:], data


def metrics():
    counts = read(TRUST)["counts"]
    counts["FinTabNetQA"] = {r["arm"]: r for r in rows(FIN)}
    return {
        split: {arm: [int(data.get(k, 0)) for k in FIELDS] for arm, data in group.items()}
        for split, group in counts.items()
    }


def holdout():
    """Expose only aggregate outcomes and first failures from the locked public run."""
    data = read(HOLDOUT)
    lock = read(LOCK)
    report = Path(REPORT).read_text(encoding="utf8")
    assert data["verified_against_prerun_lock"] is True
    assert data["input_sha256"] == lock["sha256"]["fresh-holdout-kaggle-input.zip"]
    overall = {arm: group["overall"] for arm, group in data["arms"].items()}
    reasons = {arm: {} for arm in ("Frozen S", "Candidate B", "Improved OCR")}
    pattern = r"^\| `([A-Z_]+)` \| (\d+) \| (\d+) \| (\d+) \|$"
    for code, *counts in re.findall(pattern, report, re.M):
        for arm, count in zip(reasons, counts, strict=True):
            if int(count):
                reasons[arm][code] = int(count)
    for arm, counts in reasons.items():
        assert sum(counts.values()) == overall[arm]["review"]
    return dict(
        overall=overall,
        reasons=reasons,
        input_sha256=data["input_sha256"],
        output_sha256=re.search(r"output ZIP SHA-256 = `([a-f0-9]{64})`", report)[1],
        runtime=re.search(r"Total call time was (\d+m \d+s)", report)[1],
    )


def decide(item, policy):
    return run(
        Request(**item["request"]),
        Page(**item["page"]),
        item["reads"],
        item["witness"],
        "S",
        policy,
    ).model_dump()


def simulate(item, policy):
    q = item["request"]
    cells = item["witness"]["cells"]
    i = next(i for i, c in enumerate(cells) if c["row"] == q["row"] and c["col"] == q["column"])
    value = cells[i]["raw"]
    assert cells[i - 1]["row"] == q["row"] and cells[i + 3]["col"] == q["column"]
    options = {
        "Original": value,
        "Change one digit": value[:-1] + str((int(value[-1]) + 1) % 10),
        "Take next column": cells[i - 1]["raw"],
        "Take next row": cells[i + 3]["raw"],
        "Change period": value,
        "Claim row missing": None,
    }
    base = {k: item[k] for k in ("page", "request", "witness")}
    base["policy"] = policy
    outcomes = {}
    for label, amount in options.items():
        b = deepcopy(item["reads"]["B1"])
        b.update(primary=amount, token_scores=None, raw_text="")
        if amount is None:
            b.update(status="absent", cells=[], native_abstain=True)
        else:
            assert b["cells"][0]["column"] == q["column"]
            b["cells"][0]["raw"] = amount
        if label == "Change period":
            b["basis"] = "annual"
        result = decide(dict(base, reads={"B1": b}), policy)
        assert result["status"] == ("ACCEPT" if label == "Original" else "REVIEW"), result
        outcomes[label] = dict(read=b, status=result["status"], reason=result["reasons"][0])
    return base, outcomes


def generate():
    files = dict(frozen())
    manifest = {k: digest(v) for k, v in files.items()}
    policy = yaml.safe_load(Path("configs/policy.yaml").read_bytes())
    items = {}
    for split in ("pilot", "phase4"):
        folder = Path("release/replay") / split
        for item in read(folder / "blind-replay-input.json"):
            key = item["request"]["page_id"]
            if split == "pilot" and key != HERO:
                continue
            path = f"pages/{key}.png"
            files[path] = (folder / path).read_bytes()
            assert digest(files[path]) == item["page"]["page_hash"]
            items[key] = item
    tiles = []
    for row in rows(TRACE):
        if row["arm"] != "S":
            continue
        key = row["id"]
        d = decide(items[key], policy)
        assert (d["status"], d["reasons"][0], d["value"] or "") == (
            row["status"],
            row["reason"],
            row["value"],
        )
        tiles.append({k: row[k] for k in ("id", "status", "reason", "value", "sources", "family")})
    assert len({t["id"] for t in tiles}) == len(tiles) == 120
    cases = []
    for key in [HERO, "eval-1-1-clean", "eval-3-1-hard", "eval-1-1-hard", "eval-7-1-hard"]:
        item = items[key]
        d = decide(item, policy)
        cases.append(
            dict(
                id=key,
                row=item["request"]["row"],
                column=item["request"]["column"],
                answer=item["reads"]["B1"]["primary"],
                status=d["status"],
                reason=d["reasons"][0],
                source=", ".join(d["sources"]),
            )
        )
    for c in read(NOTICE)["cases"]:
        path = c["S"]["request_id"] + ".png"
        files["pages/" + path] = (Path(POST + "notice_check") / path).read_bytes()
        assert digest(files["pages/" + path]) == c["image_hash"]
    files["pages/two-years.png"] = Path(TWO_YEARS_PNG).read_bytes()
    base, tamper = simulate(items["eval-1-1-clean"], policy)
    rerun = read(RERUN)["120"]
    assert not rerun["raw_text_changes"] and not rerun["decision_changes"]
    cand_metrics = read(CANDIDATE_METRICS)
    paired_dev = {
        arm: {
            k: cand_metrics["calibration"][arm][k]
            for k in ("N", "A", "W", "R", "Z")
        }
        for arm in ("S", "B", "OCR2")
    }
    notice_checks = read(CANDIDATE_NOTICE)
    multi = read(MULTI_SUMMARY)
    results = dict(
        sprint_b=holdout(),
        tiles=tiles,
        metrics=metrics(),
        calls=rerun["calls"],
        limits=read(NOTICE)["cases"],
        notice_checks=notice_checks,
        paired_dev=paired_dev,
        multilingual=multi,
    )
    bundle = dict(cases=cases, results=results, tamper=tamper)
    for name, obj in dict(bundle, fixture=base, hashes=manifest).items():
        files[f"data/{name}.json"] = (json.dumps(obj, indent=2) + "\n").encode()
    html = Path("scripts/demo.html").read_text(encoding="utf8")
    files["index.html"] = html.replace(
        "@DATA@", json.dumps(bundle, separators=(",", ":")).replace("<", r"\u003c")
    ).encode()
    return files


if __name__ == "__main__":
    for name, data in generate().items():
        path = Path("site") / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    print("Built static demo and verified frozen sources and page hashes.")
