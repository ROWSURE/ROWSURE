"""Rebuild the private benchmark inputs from the pinned Parquet with pyarrow 27."""
import argparse
import html
import io
import json
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rowsure.adapters import fintabnetqa_item  # noqa: E402
from rowsure.amounts import generic_lookup  # noqa: E402
from rowsure.contracts import Page  # noqa: E402
from rowsure.runner import digest, encode  # noqa: E402

PRIVATE = ROOT / "private/post_freeze"
PUBLIC = ROOT / "release/post_freeze/fintabnetqa"
WORKER = "fintabnetqa-kaggle-input.zip"
GOLD = "fintabnetqa-gold.json"


def cells(record):
    rows = re.findall(r"<tr>(.*?)</tr>", record["text_html_table"], re.S)
    return [[html.unescape(c.strip()) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            for row in rows]


def numeric(text):
    # Candidate discovery only. The scoring rule retains the printed currency.
    parsed = generic_lookup(re.sub(r"\s+", "", text))
    return (parsed[0], parsed[1] == "%") if parsed else None


def matches(record):
    reference = re.sub(r"\s+(?:thousand|million|billion)s?\.?$", "", record["gt"], flags=re.I)
    target = numeric(reference)
    if not target:
        return []
    return [(i, j, cell) for i, row in enumerate(cells(record))
            for j, cell in enumerate(row) if numeric(cell) == target]


def draw(rows, seed):
    def table(record):
        return record["qa_id"].rsplit("_", 1)[0]

    seen = {table(r) for r in rows[:60]}
    ranked = sorted(rows[60:], key=lambda r: digest(f"{seed}:{r['qa_id']}".encode()))
    for record in ranked:
        if table(record) in seen:
            continue
        hits = matches(record)
        if len(hits) == 1:
            seen.add(table(record))
            yield record, hits[0]


def make_task(record):
    data = record["image"]["bytes"]
    with Image.open(io.BytesIO(data)) as image:
        width, height = image.size
        image.verify()
    sha = digest(data)
    uid = record["qa_id"]
    req, _ = fintabnetqa_item({"id": uid, "question": record["question"]},
                              run_id="fintabnetqa-post-freeze-v1", page_id=uid,
                              page_hash=sha, arm="S")
    if req.question != record["question"] or not re.fullmatch(r"[\w.-]+", uid):
        raise ValueError("Question or ID changed")
    page = Page(run_id=req.run_id, arm="S", page_id=uid, source_sha256=sha, page_hash=sha,
                page_index=0, width=width, height=height, image_path=f"pages/{uid}.jpg",
                dpi=96, transform=[1., 0., 0., 1., 0., 0.])
    return dict(request=req.model_dump(), page=page.model_dump())


def build(rows, seed):
    from itertools import islice

    tasks, labels, images = [], {}, {}
    for record, (i, j, printed) in islice(draw(rows, seed), 40):
        task = make_task(record)
        tasks.append(task)
        labels[record["qa_id"]] = dict(row_index=i, cell_index=j, printed=printed)
        images[task["page"]["image_path"]] = record["image"]["bytes"]
    if len(labels) != 40 or len({t["page"]["page_hash"] for t in tasks}) != 40:
        raise ValueError("Expected 40 unique items and images")
    return tasks, labels, images


def main():
    import pyarrow.parquet as pq

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parquet", type=Path, nargs="?", default=ROOT / "private/fintabnetqa.parquet")
    args = parser.parse_args()
    plan = json.loads((PUBLIC / "prerun.json").read_bytes())
    if digest(args.parquet.read_bytes()) != plan["parquet_sha256"]:
        raise ValueError("Different dataset revision")
    tasks, labels, images = build(pq.read_table(args.parquet).to_pylist(), plan["seed"])
    if (list(labels) != plan["item_ids"] or digest(encode(tasks)) != plan["tasks_sha256"]
            or digest(encode(labels)) != plan["labels_sha256"]):
        raise ValueError("Draw or private input differs from preregistration")
    PRIVATE.mkdir(parents=True, exist_ok=True)
    (PRIVATE / GOLD).write_bytes(encode(labels))
    with ZipFile(PRIVATE / WORKER, "w", ZIP_DEFLATED) as archive:
        archive.writestr("tasks.json", encode(tasks))
        for name, data in images.items():
            archive.writestr(name, data)
    print("Verified 40 tasks and images. Upload only", PRIVATE / WORKER)


if __name__ == "__main__":
    main()
