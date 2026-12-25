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

MODE = "phase4"  # phase4, fintabnetqa or worker
PHASE4_COUNT = 120  # 120 or the fixed first 20, before sharding
WORKER_ROOT = None  # Optional Path containing tasks.json and pages/
SHARD_INDEX = 0
NUM_SHARDS = 1
OUT_DIR = Path("/kaggle/working/post_freeze") / MODE / str(SHARD_INDEX)
"""

BOOTSTRAP = """
import os
import subprocess
import sys
import torch

ROWSURE_REF = "freeze-v1-r2"
EXPECTED_COMMIT = "718f17fd810229644d90fcd6902eec8453e6788c"
PRECISION = "fp16"
if torch.cuda.device_count() != 2 or any(
    torch.cuda.get_device_name(i) != "Tesla T4" for i in range(2)
):
    raise RuntimeError("Select two Tesla T4 GPUs for FP16.")

repo = Path("/kaggle/working/rowsure-code")
if not repo.exists():
    subprocess.run(["git", "clone", "--no-checkout", "https://github.com/ROWSURE/ROWSURE.git", str(repo)], check=True)
subprocess.run(["git", "checkout", "--detach", ROWSURE_REF], cwd=repo, check=True)
code_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
if code_commit != EXPECTED_COMMIT:
    raise RuntimeError("Unexpected freeze-v1-r2 commit")
print("Active commit", code_commit)
os.chdir(repo)
sys.path.insert(0, str(repo / "src"))
subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements-gpu.lock",
                       "pydantic==2.14.4", "pillow==12.3.0"])
"""

SNAPSHOT = """
import json

from rowsure.patram import MODEL_ID, REVISION, hash_files, load

freeze = json.loads((repo / "freeze.json").read_bytes())
print("Frozen inference parent", freeze["git_commit"])  # d2b5f0b7...

def public_file(name):
    # The frozen tag predates the release. Read data only and verify before use.
    return subprocess.check_output(["git", "show", f"origin/main:release/replay/phase4/{name}"], cwd=repo)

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
from datetime import datetime, timezone
from rowsure.contracts import Page, Request
from rowsure.reader import PatramReader
from rowsure.runner import atomic, cached, digest, encode

if not 0 <= SHARD_INDEX < NUM_SHARDS:
    raise ValueError("Invalid shard settings")
if MODE not in ("phase4", "fintabnetqa", "worker"):
    raise ValueError("Unknown worker mode")
download = MODE == "phase4" and WORKER_ROOT is None
if download:
    worker = Path("/kaggle/temp/phase4")
    task_bytes = public_file("tasks.json")
else:
    if WORKER_ROOT is None:
        roots = [p.parent for p in Path("/kaggle/input").rglob("tasks.json")
                 if (p.parent / "pages").is_dir()]
        if len(roots) != 1:
            raise ValueError("Set WORKER_ROOT to the attached worker directory")
        WORKER_ROOT = roots[0]
    worker = Path(WORKER_ROOT).resolve()
    task_bytes = (worker / "tasks.json").read_bytes()
tasks = json.loads(task_bytes)
if MODE == "phase4":
    if digest(task_bytes) != freeze["manifests"]["synthetic_tasks"]:
        raise ValueError("Phase 4 task hash mismatch")
    if len(tasks) != 120 or PHASE4_COUNT not in (20, 120):
        raise ValueError("Use 120 or the fixed first 20")
    tasks = tasks[:PHASE4_COUNT]
if MODE == "fintabnetqa" and len(tasks) != 40:
    raise ValueError("Expected 40 FinTabNetQA tasks")
pairs = []
for item in tasks:
    if set(item) != {"request", "page"}:
        raise ValueError("Only label-free request/page pairs are allowed")
    request = Request.model_validate(item["request"])
    page = Page.model_validate(item["page"])
    if MODE == "fintabnetqa" and (request.adapter != "generic_lookup" or
                                 request.mode != "question" or not request.question):
        raise ValueError("Use generic_lookup with the original question")
    path = (worker / page.image_path).resolve()
    if download:
        data = public_file(page.image_path)
        if digest(data) != page.page_hash:
            raise ValueError("Public image hash mismatch")
        atomic(path, data)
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


snapshot, hashes = model_snapshot(worker / "snapshot" if MODE == "worker" else None)
settings = dict(precision=PRECISION, revision=REVISION, commit=code_commit,
                tasks_sha256=digest(task_bytes), model_hash=digest(encode(hashes)),
                devices=[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],
                python=sys.version.split()[0], torch=str(torch.__version__), cuda=torch.version.cuda)
processor, model = load(str(snapshot), precision=PRECISION)
reader = PatramReader(processor, model)
started = datetime.now(timezone.utc).isoformat()
reads = []
for index, (request, page) in enumerate(shard, 1):
    for arm in ("B0", "B1"):
        reads.append(cached(reader, request, page, arm, settings, OUT_DIR).model_dump())
    print(f"Completed {index}/{len(shard)} requests", flush=True)
data = encode(reads)
atomic(OUT_DIR / "reads.json", data)
atomic(OUT_DIR / "run.json", encode(dict(settings=settings, shard=SHARD_INDEX,
       mode=MODE, selected=len(tasks), loop_started_utc=started,
       finished_utc=datetime.now(timezone.utc).isoformat(), shards=NUM_SHARDS, count=len(reads), reads_sha256=digest(data))))
print(f"Saved {len(reads)} reads with {sum(bool(r['fault']) for r in reads)} faults.")
"""

JUDGE_DEMO_CONFIG = """
from pathlib import Path

IMAGE_PATH = None  # Optional Path to your own PNG or JPEG
PROGRAMME = "UG"
ROW_LABEL = "Residence charge"
COLUMN_LABEL = "Plan C"
TABLE_TITLE = "Evaluation fee table"
BASIS = "semester"
CURRENCY = "INR"
"""

JUDGE_INSTALL = """
subprocess.check_call([sys.executable, "-m", "pip", "install", "tesserocr==2.13.0",
                       "opencv-python-headless==4.14.0.94", "pyyaml==6.0.5"])
"""

JUDGE_DEMO_RUN = """
import urllib.request
import yaml
from PIL import Image, ImageDraw
from IPython.display import display
from rowsure.arms import run
from rowsure.contracts import Page, Request
from rowsure.locate import RealWitness
from rowsure.reader import PatramReader, recover_primary
from rowsure.reconcile import select
from rowsure.runner import digest

tessdata = repo / "private/tessdata"
tessdata.mkdir(parents=True, exist_ok=True)
expected = yaml.safe_load((repo / "configs/scope.yaml").read_text())["ocr"]["traineddata_sha256"]
for language in ("eng",):
    path = tessdata / f"{language}.traineddata"
    if not path.exists():
        url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/{path.name}"
        with urllib.request.urlopen(url, timeout=60) as response:
            path.write_bytes(response.read())
    if digest(path.read_bytes()) != expected[language]:
        raise ValueError(f"Unexpected Tesseract data hash for {language}")

policy_bytes = (repo / "configs/policy.yaml").read_bytes()
policy = yaml.safe_load(policy_bytes)
if digest(policy_bytes) != freeze["policy_sha256"] or policy["allow_common"] is not False:
    raise ValueError("Unexpected frozen policy")

image_path = IMAGE_PATH
if image_path is None:
    name = "eval-1-1-clean.png"
    attached = list(Path("/kaggle/input").rglob(name))
    data = attached[0].read_bytes() if attached else public_file("pages/" + name)
    if digest(data) != "690bc0e0f6dfaeb7b5cf6dd34e41d8574290c1319bbb21eca35a232f313b5d17":
        raise ValueError("Sample image hash mismatch")
    image_path = Path("/kaggle/working") / name
    image_path.write_bytes(data)
image = Image.open(image_path).convert("RGB")
sha = digest(image_path.read_bytes())
page = Page(run_id="judge-demo", page_id="judge-page", arm="S", page_hash=sha,
            source_sha256=sha, page_index=0, image_path=str(image_path),
            width=image.width, height=image.height, dpi=96, transform=[1., 0., 0., 1., 0., 0.])
req = Request(
    run_id=page.run_id, page_hash=sha, arm="S", request_id="judge-1", page_id=page.page_id,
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
"""

JUDGE_INFERENCE = """
snapshot, _ = model_snapshot()
processor, model = load(str(snapshot), precision=PRECISION)
reader = PatramReader(processor, model)
reads = {a: reader.read(page, req, a) for a in ("B0", "B1")}
witness = RealWitness(tessdata=tessdata).extract(page)
decision = run(req, page, reads, witness, "S", policy)
"""

JUDGE_DISPLAY = """
canvas = image.copy()
structured = recover_primary(req, reads["B1"])
try:
    _, entries = select(req, witness, req.row, req.table_title, column=req.column,
                        candidate=structured.primary)
except ValueError:
    entries = []
bound = [cell for address, cell in entries if address in decision.sources]
for cell in bound:
    b = cell.bbox
    ImageDraw.Draw(canvas).rectangle((b.x0, b.y0, b.x1, b.y1), outline="#008663", width=5)
display(canvas)
print("Direct Patram", reads["B0"].primary)
print("Structured Patram", structured.primary, "(raw primary", reads["B1"].primary, ")")
print("OCR at bound cell", [c.raw for c in bound] or "No bound cell")
explanation = {
    "ACCEPT": "Structured Patram and OCR agree on the amount in the outlined cell.",
    "REVIEW": "The checks could not confirm a unique, reliable answer. Check the page manually.",
    "ABSTAIN": "The requested entry was judged absent. No amount was released.",
}
print(decision.status, decision.value, explanation[decision.status], *decision.reasons)
"""

JUDGE_JSON = """
print(json.dumps(dict(decision=decision.model_dump(),
                      readings={a: r.raw_text for a, r in reads.items()}), indent=2))
"""


def run_shard_notebook():
    return _nb([
        _md(["# RowSure public worker\n",
             "Use internet, approved Patram access, HF_TOKEN and FP16 on two Tesla T4 GPUs. "
             "Route D is a reproduction on unsealed pages. Run all 120 or the fixed first 20. "
             "Before publication set WORKER_ROOT to the mounted Phase 4 folder. "
             "Use one shard for reproduce.py --reads and keep run.json beside reads.json.\n\n",
             "For Step 2 choose fintabnetqa and attach the 40-item worker with tasks.json "
             "and pages/. Supply label-free Request and Page pairs with generic_lookup, "
             "question mode and the unchanged question. Keep benchmark images private. "
             "Use worker for other attached jobs."]),
        _code(RUN_SHARD_SETUP),
        _code(BOOTSTRAP),
        _code(SNAPSHOT),
        _code(RUN_SHARD_EXEC),
    ])


def judge_demo_notebook():
    return _nb([
        _md(["# RowSure judge demo\n",
             "Enable internet, approved Patram access and HF_TOKEN in Kaggle Secrets. "
             "Select two Tesla T4 GPUs for FP16. REVIEW is normal on real notices. "
             "RowSure can accept a matching cell on the wrong notice. Check the issuer and date yourself.\n\n",
             "The synthetic sample should return ACCEPT, 57,916. Before publication attach "
             "eval-1-1-clean.png. For another page set IMAGE_PATH and update the fields below."]),
        _code(JUDGE_DEMO_CONFIG),
        _code(BOOTSTRAP),
        _code(SNAPSHOT),
        _code(JUDGE_INSTALL),
        _code(JUDGE_DEMO_RUN),
        _code(JUDGE_INFERENCE),
        _code(JUDGE_DISPLAY),
        _code(JUDGE_JSON),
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
