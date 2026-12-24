"""Compare reader prompts on one label-free page pack. Runs on the GPU worker and holds no answers."""

import json
import time
from pathlib import Path

from rowsure.contracts import Page, Request
from rowsure.reader import PatramReader
from rowsure.runner import atomic, cached, digest, encode

# name: (arm, reader options). Only the prompt and its output limit differ.
VARIANTS = {
    "direct": ("B0", dict(direct="direct", cap=512)),
    "direct_title": ("B0", dict(direct="direct_title", cap=512)),
    "block_json": ("B1", dict(block="block_json", cap=512)),
    "block_table_candidate": ("B1", dict(block="block_table_candidate", cap=512)),
    "block_html": ("B1", dict(block="block_html", cap=2048)),
}


def load_tasks(worker):
    worker = Path(worker).resolve()
    data = (worker / "tasks.json").read_bytes()
    pairs = []
    for item in json.loads(data):
        q, p = Request.model_validate(item["request"]), Page.model_validate(item["page"])
        path = (worker / p.image_path).resolve()
        if not path.is_relative_to(worker / "pages") or digest(path.read_bytes()) != p.page_hash:
            raise ValueError("page path or hash mismatch")
        if (q.run_id, q.page_id, q.page_hash) != (p.run_id, p.page_id, p.page_hash):
            raise ValueError("request and page mismatch")
        pairs.append((q, p.model_copy(update={"image_path": str(path)})))
    if not pairs or len({q.request_id for q, _ in pairs}) != len(pairs):
        raise ValueError("empty or duplicate tasks")
    return pairs, digest(data)


def once(ask_fn):
    """Reuse a reply when page and prompt are identical, so one HTML call serves a whole page."""
    seen = {}

    def ask(processor, model, image, prompt, cap):
        spot = (getattr(image, "filename", None), prompt, cap)
        if spot not in seen:
            seen[spot] = ask_fn(processor, model, image, prompt, cap)
        return seen[spot]

    return ask


def run(worker, out, processor, model, settings, *, ask_fn=None, prompt_dir="prompts", log=print):
    """Save reads after every call, starting with one request on every prompt as an early check."""
    from rowsure.patram import ask

    pairs, tasks_hash = load_tasks(worker)
    settings = dict(settings, tasks_sha256=tasks_hash)
    shared = once(ask_fn or ask)
    readers = {name: (arm, PatramReader(processor, model, prompt_dir=prompt_dir, ask_fn=shared, **options))
               for name, (arm, options) in VARIANTS.items()}
    reads = {name: {} for name in VARIANTS}

    def read(name, q, page):
        arm, reader = readers[name]
        r = cached(reader, q, page, arm, settings, out)
        reads[name][q.request_id] = r.model_dump()
        return r

    for name in VARIANTS:
        r = read(name, *pairs[0])
        log(f"--- {name}: {r.status} {r.fault.code if r.fault else ''}\n{(r.raw_text or '')[:700]}")
    for name in VARIANTS:
        start = time.perf_counter()
        for q, page in pairs[1:]:
            read(name, q, page)
        faults = sum(bool(r["fault"]) for r in reads[name].values())
        log(f"{name}: {len(reads[name])} reads, {faults} faults, {time.perf_counter() - start:.0f} s")
        atomic(Path(out) / f"reads_{name}.json", encode(list(reads[name].values())))
    atomic(Path(out) / "run.json", encode(dict(settings=settings, variants=list(VARIANTS), requests=len(pairs))))


def ocr(worker, out, tessdata):
    """Run OCR once per page, in a separate process from the model."""
    from rowsure.locate import extract

    records = {}
    for _, page in load_tasks(worker)[0]:
        if page.page_id not in records:
            start = time.perf_counter()
            w = extract(page, tessdata=tessdata)
            records[page.page_id] = dict(witness=w.model_dump(), seconds=time.perf_counter() - start)
    atomic(Path(out) / "witnesses.json", encode(records))
    clean = sum(r["witness"]["status"] == "read" and not any(t["flags"] for t in r["witness"]["tables"])
                for r in records.values())
    print(f"OCR finished: {len(records)} pages, {clean} with no layout warning")


if __name__ == "__main__":
    import sys

    ocr(*sys.argv[1:4])
