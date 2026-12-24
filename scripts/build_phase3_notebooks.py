"""Build clean Phase 3 Kaggle notebooks: run_shard.ipynb and judge_demo.ipynb."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _nb(cells):
    return {
        "nbformat": 4,
        "nbformat_minor": 4,
        "metadata": {
            "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}
        },
        "cells": cells,
    }


def _md(lines):
    return {"cell_type": "markdown", "metadata": {}, "source": lines}


def _code(source):
    lines = [line + "\n" for line in source.strip().splitlines()]
    if lines:
        lines[-1] = lines[-1].rstrip("\n")
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines}


RUN_SHARD_SETUP = """
import json
from pathlib import Path

PRECISION = "fp16"  # "fp16" (2x T4) or "bf16" (20GB+ GPU)
SHARD_INDEX = 0
NUM_SHARDS = 1
WORKER_ROOT = Path("/kaggle/input/rowsure-worker")
OUT_DIR = Path("/kaggle/working/shard_out")
OUT_DIR.mkdir(parents=True, exist_ok=True)
"""

RUN_SHARD_EXEC = """
from rowsure.contracts import Page, Request
from rowsure.patram import load
from rowsure.reader import PatramReader
from rowsure.runner import run_batch

tasks = json.loads((WORKER_ROOT / "tasks.json").read_text(encoding="utf-8"))
shard = [t for idx, t in enumerate(tasks) if idx % NUM_SHARDS == SHARD_INDEX]
processor, model = load(str(WORKER_ROOT / "snapshot"), precision=PRECISION)
reader = PatramReader(processor, model)
requests = [Request.model_validate(item["request"]) for item in shard]
pages = {item["page"]["page_id"]: Page.model_validate(item["page"]) for item in shard}
reads = run_batch(requests, pages, reader, OUT_DIR / "reads.json")
(OUT_DIR / "run.json").write_text(
    json.dumps({"precision": PRECISION, "shard": SHARD_INDEX, "count": len(reads)}, indent=2),
    encoding="utf-8",
)
print(f"Completed shard {SHARD_INDEX}/{NUM_SHARDS}: {len(reads)} reads")
"""

JUDGE_DEMO_CONFIG = """
from pathlib import Path

PRECISION = "bf16"  # "bf16" for 20GB+ GPU or "fp16" for 2x T4
IMAGE_PATH = Path("/kaggle/input/demo/page.png")
PROGRAMME = "BTech"
ROW_LABEL = "Tuition Fee"
COLUMN_LABEL = "Plan A"
BASIS = "semester"
CURRENCY = "INR"
"""

JUDGE_DEMO_RUN = """
import json
from rowsure.contracts import Request
from rowsure.locate import RealWitness
from rowsure.patram import load
from rowsure.pipeline import Pipeline, ingest_and_run
from rowsure.reader import PatramReader
from rowsure.reconcile import RealReconciler

processor, model = load("/kaggle/working/snapshot", precision=PRECISION)
reader = PatramReader(processor, model)
witness = RealWitness(tessdata="private/tessdata")
pipeline = Pipeline(reader, witness, RealReconciler(), {"allow_common": True})

req = Request(
    run_id="judge-demo",
    page_hash="0" * 64,
    arm="F",
    request_id="judge-1",
    page_id="judge-page",
    adapter="campus_fee",
    mode="specific",
    programme=PROGRAMME,
    row=ROW_LABEL,
    column=COLUMN_LABEL,
    basis=BASIS,
    currency=CURRENCY,
    is_table_crop=False,
)
decision = ingest_and_run(IMAGE_PATH.read_bytes(), 0, req, pipeline, "F", output_dir="/kaggle/working/demo")
print(json.dumps(decision.model_dump(), indent=2))
"""


def run_shard_notebook():
    return _nb([
        _md(["# RowSure Phase 3 · Sharded Worker Runner\n", "Runs one shard of requests in `fp16` (dual T4) or `bf16` (20 GB+ GPU)."]),
        _code(RUN_SHARD_SETUP),
        _code(RUN_SHARD_EXEC),
    ])


def judge_demo_notebook():
    return _nb([
        _md(["# RowSure Phase 3 · Organizer Judge Demo\n", "Upload one page, specify row and column, and run the end-to-end verified pipeline."]),
        _code(JUDGE_DEMO_CONFIG),
        _code(JUDGE_DEMO_RUN),
    ])


def main():
    (ROOT / "kaggle" / "run_shard.ipynb").write_text(
        json.dumps(run_shard_notebook(), indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "kaggle" / "judge_demo.ipynb").write_text(
        json.dumps(judge_demo_notebook(), indent=2) + "\n", encoding="utf-8"
    )
    print("Built kaggle/run_shard.ipynb and kaggle/judge_demo.ipynb")


if __name__ == "__main__":
    main()
