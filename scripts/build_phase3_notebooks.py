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
from pathlib import Path

ROWSURE_REF = "origin/phase3"
PRECISION = "fp16"  # "fp16" (2x T4) or "bf16" (20GB+ GPU)
SHARD_INDEX = 0
NUM_SHARDS = 1
WORKER_DATASET = "rowsure-phase-3-pilot"
OUT_DIR = Path(f"/kaggle/working/shard_out/{SHARD_INDEX}")
"""

BOOTSTRAP = """
import os
import subprocess
import sys
from pathlib import Path

import torch

if PRECISION == "fp16":
    if torch.cuda.device_count() != 2 or any(
        "T4" not in torch.cuda.get_device_name(i) for i in range(2)
    ):
        raise RuntimeError("Select GPU T4 x2 for FP16.")
elif PRECISION == "bf16":
    if (torch.cuda.device_count() != 1 or torch.cuda.get_device_capability()[0] < 8
            or torch.cuda.get_device_properties(0).total_memory < 20_000_000_000):
        raise RuntimeError("Select one native BF16 CUDA GPU with at least 20 GB (for example, L4).")
else:
    raise ValueError("Unknown precision")

repo = Path("/kaggle/working/rowsure-code")
if not repo.exists():
    subprocess.run(["git", "clone", "--no-checkout", "https://github.com/ROWSURE/ROWSURE.git", str(repo)], check=True)
subprocess.run(["git", "checkout", "--detach", ROWSURE_REF], cwd=repo, check=True)
code_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
os.chdir(repo)
sys.path.insert(0, str(repo / "src"))
subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements-gpu.lock",
                       "pydantic==2.14.4", "pillow==12.3.0"])
"""

SNAPSHOT = """
import json

from rowsure.patram import MODEL_ID, REVISION, hash_files, load

def model_snapshot(attached=None):
    if attached and attached.is_dir():
        snapshot = attached
    else:
        from huggingface_hub import snapshot_download
        from kaggle_secrets import UserSecretsClient

        try:
            token = UserSecretsClient().get_secret("HF_TOKEN")
            snapshot = Path(snapshot_download(MODEL_ID, revision=REVISION, token=token,
                                             local_dir="/kaggle/temp/rowsure-patram"))
        except Exception:
            raise RuntimeError("Check HF_TOKEN, internet, Patram approval and available disk.") from None
    hashes = hash_files(snapshot)
    reviewed = json.loads((repo / "kaggle/reviewed_code_hashes.json").read_text(encoding="utf-8"))
    if {name: digest for name, digest in hashes.items() if name.endswith(".py")} != reviewed:
        raise ValueError("Patram snapshot contains unreviewed code.")
    os.environ.pop("HF_TOKEN", None)
    os.environ["HF_HUB_OFFLINE"] = "1"
    return snapshot, hashes
"""

RUN_SHARD_EXEC = """
from rowsure.contracts import Page, Request
from rowsure.reader import PatramReader
from rowsure.runner import atomic, cached, digest, encode

if not 0 <= SHARD_INDEX < NUM_SHARDS:
    raise ValueError("Invalid shard settings")
mounts = [p for p in Path("/kaggle/input").rglob(WORKER_DATASET) if (p / "tasks.json").is_file()]
if len(mounts) != 1:
    raise ValueError("Attach exactly one named worker dataset containing tasks.json and pages/.")
worker = mounts[0].resolve()
task_bytes = (worker / "tasks.json").read_bytes()
tasks = json.loads(task_bytes)
pairs = []
for item in tasks:
    request = Request.model_validate(item["request"])
    page = Page.model_validate(item["page"])
    path = (worker / page.image_path).resolve()
    if not path.is_relative_to(worker / "pages") or digest(path.read_bytes()) != page.page_hash:
        raise ValueError("Worker image path or hash mismatch")
    if (request.run_id, request.page_id, request.page_hash) != (page.run_id, page.page_id, page.page_hash):
        raise ValueError("Worker request and page provenance mismatch")
    pairs.append((request, page.model_copy(update={"image_path": str(path)})))
if len({q.request_id for q, _ in pairs}) != len(pairs):
    raise ValueError("Duplicate worker request ID")
shard = pairs[SHARD_INDEX::NUM_SHARDS]
if not shard:
    raise ValueError("Empty shard")

snapshot, hashes = model_snapshot(worker / "snapshot")
settings = dict(precision=PRECISION, revision=REVISION, commit=code_commit,
                tasks_sha256=digest(task_bytes), model_hash=digest(encode(hashes)),
                devices=[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
                python=sys.version.split()[0], torch=str(torch.__version__), cuda=torch.version.cuda)
processor, model = load(str(snapshot), precision=PRECISION)
reader = PatramReader(processor, model)
reads = []
for index, (request, page) in enumerate(shard, 1):
    for arm in ("B0", "B1"):
        reads.append(cached(reader, request, page, arm, settings, OUT_DIR).model_dump())
    print(f"Completed {index}/{len(shard)} requests", flush=True)
data = encode(reads)
atomic(OUT_DIR / "reads.json", data)
atomic(OUT_DIR / "run.json", encode(dict(settings=settings, shard=SHARD_INDEX,
       shards=NUM_SHARDS, count=len(reads), reads_sha256=digest(data))))
print(f"Saved {len(reads)} reads with {sum(bool(r['fault']) for r in reads)} faults.")
"""

JUDGE_DEMO_CONFIG = """
from pathlib import Path

ROWSURE_REF = "origin/phase3"
PRECISION = "fp16"  # "bf16" for a native BF16 GPU with 20 GB+ or "fp16" for 2x T4
IMAGE_PATH = Path("fixtures/specific.png")  # Or use an absolute path to an attached image.
PROGRAMME = "UG"
ROW_LABEL = "Seat rent"
COLUMN_LABEL = "Plan B"
TABLE_TITLE = "Fictional UG hostel fee"
BASIS = "semester"
CURRENCY = "INR"
"""

JUDGE_DEMO_RUN = """
import urllib.request
import yaml
from rowsure.contracts import Request
from rowsure.locate import RealWitness
from rowsure.pipeline import Pipeline, ingest_and_run
from rowsure.reader import PatramReader
from rowsure.reconcile import RealReconciler
from rowsure.runner import digest

subprocess.check_call([sys.executable, "-m", "pip", "install", "tesserocr==2.13.0",
                       "opencv-python-headless==4.14.0.94", "pypdfium2==5.16.0", "pyyaml==6.0.5"])
tessdata = repo / "private/tessdata"
tessdata.mkdir(parents=True, exist_ok=True)
expected = yaml.safe_load((repo / "configs/scope.yaml").read_text())["ocr"]["traineddata_sha256"]
for language in ("eng", "hin"):
    path = tessdata / f"{language}.traineddata"
    if not path.exists():
        url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/{path.name}"
        with urllib.request.urlopen(url, timeout=60) as response:
            path.write_bytes(response.read())
    if digest(path.read_bytes()) != expected[language]:
        raise ValueError(f"Unexpected Tesseract data hash for {language}")

snapshot, _ = model_snapshot()
processor, model = load(str(snapshot), precision=PRECISION)
reader = PatramReader(processor, model)
witness = RealWitness(tessdata=tessdata)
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
    table_title=TABLE_TITLE,
    is_table_crop=False,
)
decision = ingest_and_run(IMAGE_PATH.read_bytes(), 0, req, pipeline, "F", output_dir="/kaggle/working/demo")
print(json.dumps(decision.model_dump(), indent=2))
"""


def run_shard_notebook():
    return _nb([
        _md(["# RowSure Phase 3 · Sharded Worker Runner\n", "Runs one shard of requests in `fp16` (dual T4) or `bf16` (20 GB+ GPU)."]),
        _code(RUN_SHARD_SETUP),
        _code(BOOTSTRAP),
        _code(SNAPSHOT),
        _code(RUN_SHARD_EXEC),
    ])


def judge_demo_notebook():
    return _nb([
        _md(["# RowSure Phase 3 · Organizer Judge Demo\n", "Upload one page, specify row and column, and run the end-to-end verified pipeline."]),
        _code(JUDGE_DEMO_CONFIG),
        _code(BOOTSTRAP),
        _code(SNAPSHOT),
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
