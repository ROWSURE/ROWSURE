"""Compare Phase 3 decisions using two saved runs and the same local OCR evidence."""
import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rowsure.arms import run  # noqa: E402
from rowsure.contracts import Page, Read, Request  # noqa: E402
from rowsure.locate import RealWitness  # noqa: E402
from rowsure.metrics import compare_precision_decisions  # noqa: E402
from rowsure.runner import digest  # noqa: E402


def load_reads(out, precision, task_hash):
    meta = json.loads((out / "run.json").read_bytes())
    raw = (out / "reads.json").read_bytes()
    settings = meta["settings"]
    if (settings["precision"], settings["tasks_sha256"], meta["reads_sha256"]) != (
        precision, task_hash, digest(raw)
    ) or meta["shard"] != 0 or meta["shards"] != 1 or meta["count"] != 48:
        raise ValueError(f"unexpected {precision} run metadata")
    rows = [Read.model_validate(row) for row in json.loads(raw)]
    indexed = {(r.request_id, r.arm): r for r in rows}
    if len(rows) != 48 or len(indexed) != 48 or any(r.origin != "model" for r in rows):
        raise ValueError(f"expected 48 unique model reads in {precision}")
    return settings, indexed


def compare(pilot, fp16, bf16, tessdata, arm):
    expected_ocr = yaml.safe_load((ROOT / "configs/scope.yaml").read_bytes())["ocr"]["traineddata_sha256"]
    for language, expected in expected_ocr.items():
        if digest((tessdata / f"{language}.traineddata").read_bytes()) != expected:
            raise ValueError(f"unexpected {language} OCR model")
    task_bytes = (pilot / "tasks.json").read_bytes()
    tasks = json.loads(task_bytes)
    if len(tasks) != 24 or len({t["page"]["page_hash"] for t in tasks}) != 24:
        raise ValueError("expected 24 different pilot pages")
    decisions = {"fp16": [], "bf16": []}
    fp_settings, fp_reads = load_reads(fp16, "fp16", digest(task_bytes))
    bf_settings, bf_reads = load_reads(bf16, "bf16", digest(task_bytes))
    if any(fp_settings[k] != bf_settings[k] for k in ("commit", "revision", "model_hash")):
        raise ValueError("precision runs used different code or model revisions")
    witness = RealWitness(tessdata=tessdata)
    for item in tasks:
        q, page = Request.model_validate(item["request"]), Page.model_validate(item["page"])
        image_path = (pilot / page.image_path).resolve()
        if not image_path.is_relative_to((pilot / "pages").resolve()) or digest(image_path.read_bytes()) != page.page_hash:
            raise ValueError("pilot page mismatch")
        page = page.model_copy(update={"image_path": str(image_path)})
        w = witness.extract(page)
        if w.status == "not_run":
            raise ValueError("pilot OCR did not run")
        for precision, indexed in (("fp16", fp_reads), ("bf16", bf_reads)):
            reads = {a: indexed[(q.request_id, a)] for a in ("B0", "B1")}
            if any((r.page_hash, r.run_id) != (q.page_hash, q.run_id) for r in reads.values()):
                raise ValueError("pilot read provenance mismatch")
            if any(r.fault and r.fault.code == "READ_FAULT" for r in reads.values()):
                raise ValueError("pilot contains a runtime read fault")
            decisions[precision].append(run(q, page, reads, w, arm, {"allow_common": True}))
    return compare_precision_decisions(decisions["fp16"], decisions["bf16"], max_diff=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("pilot", "fp16", "bf16", "tessdata"):
        parser.add_argument(f"--{label}", type=Path, required=True)
    parser.add_argument("--arm", choices=("S", "U", "I", "F"), required=True)
    args = parser.parse_args()
    result = compare(args.pilot, args.fp16, args.bf16, args.tessdata, args.arm)
    print(json.dumps(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
