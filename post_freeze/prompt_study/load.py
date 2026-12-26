"""Exact-run loader. Validate bytes before parsing. Never execute or extract archive code."""

import json
import sys
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from rowsure.contracts import Gold, Page, Read, Request, Witness  # noqa: E402
from rowsure.patram import MODEL_ID, REVISION  # noqa: E402

WORKER = "eaa13c6e62150deed115911de9bbc6c36b2c30d2"
BASE = "62c525c2cbaea1ec5054d0226261a57e3497a140"
PINS = dict(
    pack="3db35223dc91b4d7534ab27a1d28734b17158776e3415391218117aaaa7b716f",
    results="b6dc1d2ae43cf251dcc467092c2ccd6ead76525bcd2c17179ca4f72fb204a6ca",
    key="55ca2cb8b42cf2b92ef761a375827fb5991f691c18935cdff96317dc53065b7d",
    historical="d8b50550092f17614a2848bb68364095844673185b8707d60c847b230d1bc4fd",
)
OCR = "8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba"
PROMPTS = ["direct", "direct_title", "block_json", "block_table_candidate", "block_html"]
SETTINGS = dict(
    commit=WORKER,
    revision="02bef1fe7f87ee19288aacca852a7314567e3d96",
    devices=["Tesla T4"] * 2,
    precision="fp16",
    cuda="13.0",
    python="3.13.16",
    torch="2.11.0+cu130",
    model_hash="f85f38857c580f404a5b5ce0c94b4870346a5b1de667cbe7573d0756091dbf92",
    tasks_sha256="8a37958dcd1c6905aa79e8fc9ecff6e224ef8e17a7cbe6d37b9027b0d74feb01",
)


@dataclass
class Study:
    tasks: dict
    images: dict
    witnesses: dict
    reads: dict
    truth: dict
    historical: dict


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def pinned(path, name):
    raw = Path(path).read_bytes()
    require(digest(raw) == PINS[name], name + " SHA-256 mismatch")
    return raw


def unique(items):
    result = {}
    for k, v in items:
        require(k not in result, "duplicate key or ID")
        result[k] = v
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique)


def validate_run(run, commit, task_bytes):
    require(
        commit == WORKER
        and MODEL_ID == "bharatgenai/Patram1.5-7B"
        and REVISION == SETTINGS["revision"],
        "worker/model mismatch",
    )
    require(run == dict(settings=SETTINGS, variants=PROMPTS, requests=72), "settings mismatch")
    require(digest(task_bytes) == SETTINGS["tasks_sha256"], "task hash mismatch")


def aligned(q, x):
    return (q.run_id, q.page_hash) == (x.run_id, x.page_hash)


def index_reads(records, tasks, name):
    reads = unique((r.request_id, r) for r in map(Read.model_validate, records))
    require(reads.keys() == tasks.keys(), "missing or foreign read")
    shared = {}
    for uid, r in reads.items():
        q, p = tasks[uid]
        require(
            aligned(q, r)
            and r.arm == ("B0" if name in PROMPTS[:2] else "B1")
            and r.origin == "model"
            and r.prompt_id == name
            and r.elapsed_seconds is not None
            and r.elapsed_seconds > 0,
            "invalid read provenance",
        )
        if name == "block_html":
            call = (r.raw_text, r.elapsed_seconds, r.hit_cap, r.n_in_tokens, r.n_out_tokens)
            require(
                r.table_html == r.raw_text and shared.setdefault(p.page_id, call) == call,
                "inconsistent shared HTML call",
            )
    return reads


def validate_witness(page, w):
    require(
        aligned(page, w)
        and w.arm == page.arm
        and w.status == "read"
        and w.engine == "tesserocr"
        and w.model_sha256 == OCR
        and w.engine_version == "2.13.0"
        and w.words
        and not w.fault,
        "OCR mismatch",
    )


def load(pack, results, key, historical=None):
    historical = historical or Path(key).parent.parent / "report.json"
    history = parse(pinned(historical, "historical"))
    require(history["results_sha256"] == PINS["results"], "foreign historical report")
    with (
        ZipFile(BytesIO(pinned(pack, "pack"))) as src,
        ZipFile(BytesIO(pinned(results, "results"))) as ret,
    ):
        for z in (src, ret):
            require(len(z.namelist()) == len(set(z.namelist())), "duplicate ZIP member")
        require(
            set(ret.namelist())
            == {"run.json", "witnesses.json", *("reads_" + n + ".json" for n in PROMPTS)},
            "unexpected results",
        )
        raw = src.read("tasks.json")
        validate_run(parse(ret.read("run.json")), src.read("code/COMMIT").decode(), raw)
        pages, images, tasks = {}, {}, {}
        for task in parse(raw):
            require(set(task) == {"request", "page"}, "unexpected task fields")
            q, p = Request.model_validate(task["request"]), Page.model_validate(task["page"])
            require(
                q.request_id not in tasks
                and q.page_id == p.page_id
                and aligned(q, p)
                and q.arm == p.arm == "F",
                "bad request",
            )
            require(
                p.image_path == "pages/" + p.page_id + ".png" and Path(p.page_id).name == p.page_id,
                "image path",
            )
            require(pages.setdefault(p.page_id, p) == p, "inconsistent page")
            if p.page_id not in images:
                data = src.read(p.image_path)
                require(digest(data) == p.page_hash == p.source_sha256, "page digest")
                with Image.open(BytesIO(data)) as im:
                    require(
                        im.size == (p.width, p.height) and im.format == "PNG", "image dimensions"
                    )
                    im.verify()
                images[p.page_id] = data
            tasks[q.request_id] = (q, p)
        require(
            len(tasks) == 72 and len(pages) == len({p.page_hash for p in pages.values()}) == 24,
            "incomplete study",
        )
        saved = parse(ret.read("witnesses.json"))
        require(saved.keys() == pages.keys(), "missing or foreign witness")
        witnesses = {}
        for pid, p in pages.items():
            w = Witness.model_validate(saved[pid]["witness"])
            validate_witness(p, w)
            witnesses[pid] = w
        reads = {
            name: index_reads(parse(ret.read("reads_" + name + ".json")), tasks, name)
            for name in PROMPTS
        }
    truth = unique((item["gold"]["request_id"], item) for item in parse(pinned(key, "key")))
    require(truth.keys() == tasks.keys(), "key join mismatch")
    for uid, item in truth.items():
        g = Gold.model_validate(item["gold"])
        q, p = tasks[uid]
        require(aligned(q, g) and g.parent_id == p.page_id and g.arm == q.arm, "foreign key")
    return Study(tasks, images, witnesses, reads, truth, history)
