"""Validate private teammate exports and seal a deterministic, label-free worker."""

import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from rowsure.amounts import campus_fee  # noqa: E402
from rowsure.contracts import Page, Request  # noqa: E402

PRIVATE = ROOT / "private/post_freeze/fresh_holdout"
PUBLIC = ROOT / "release/post_freeze"
LOCK = PUBLIC / "fresh_holdout_prerun_lock.json"
WORKER = "fresh-holdout-kaggle-input.zip"
SOURCES = ["Teammate1_fresh01_03.zip", "Teammate2_fresh04_06_FIXED.zip", "Teammate3_fresh07_10.zip"]
BASIS = {"annual": "year", "semester": "semester", "one-time": "admission"}
TRAPS = ("missing_row", "wrong_year", "wrong_group")
PENDING = "AI-audit-pending-human"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def worker_zip(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            archive.writestr(info, data)
    return stream.getvalue()


def rows(data):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    result = list(reader)
    require(
        result and all(None not in r and None not in r.values() for r in result), "Malformed CSV"
    )
    return result


def csv_bytes(records, key):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(sorted(records, key=lambda r: r[key]))
    return out.getvalue().encode()


def identity(name):
    return re.sub(r"\W+", "", name.split("(")[0].casefold())


def domain(url):
    host = urlsplit(url).hostname
    require(host, "Missing institution domain")
    return ".".join(host.split(".")[-(3 if host.endswith(".in") else 2) :])


def worker_id(row):
    # Source request suffixes encode the within-page position. Keep the join private.
    return sha(row["request_id"].encode())[:24]


def task(row, page):
    year = row["academic_year"].strip()
    title = row["table_title"].strip()
    if year and year not in title:
        title += f" ({year})"
    q = Request(
        run_id=page.run_id,
        page_hash=page.page_hash,
        page_id=page.page_id,
        arm="S",
        request_id=worker_id(row),
        adapter="campus_fee",
        mode="specific",
        is_table_crop=False,
        table_title=title,
        programme=row["programme"].strip(),
        row=row["row_label"].strip(),
        column=row["column_label"].strip(),
        basis=BASIS[row["basis"]],
        currency=row["currency"],
    )
    question = (ROOT / "prompts/direct.txt").read_text(encoding="utf8").format(**q.model_dump())
    require(question.strip() and q.row and q.column and title, "Empty question or scope")
    return dict(
        request_id=q.request_id,
        institution_id=page.page_id[:-3],
        image_file=page.image_path,
        question=question,
        request=q.model_dump(),
        page=page.model_dump(),
    )


def merge():
    licences = []
    labels = []
    images = {}
    for i, filename in enumerate(SOURCES, 1):
        with zipfile.ZipFile(ROOT / "private/incoming_zips" / filename) as z:
            require(len(set(z.namelist())) == len(z.namelist()), "Duplicate ZIP entry")
            licences.extend(rows(z.read(f"licences_t{i}.csv")))
            labels.extend(rows(z.read(f"labels_t{i}.csv")))
            for name in z.namelist():
                if name.lower().endswith(".png"):
                    key = "images/" + Path(name).name
                    require(key not in images, "Duplicate image name")
                    images[key] = z.read(name)
    return licences, labels, images


def validate(licences, labels, images):
    ids = {f"fresh-{i:02}" for i in range(1, 11)}
    expected = {f"{i}-p{j}" for i in ids for j in range(1, 4)}
    require(
        len(licences) == 30 and {r["page_id"] for r in licences} == expected, "Licence coverage"
    )
    require(set(images) == {f"images/{p}.png" for p in expected}, "Image coverage")
    excluded = rows((ROOT / "configs/licences.csv").read_bytes())
    prior = {identity(r["institution"]) for r in excluded}
    hosts = {domain(r["url"]) for r in excluded}
    require(
        len({identity(r["institution"]) for r in excluded if r["split"] != "excluded"}) == 14,
        "Exclusion list",
    )
    institutions = {}
    pages = {}
    for r in licences:
        pid = r["page_id"]
        name = identity(r["institution"])
        require(
            name and name not in prior and domain(r["pdf_url"]) not in hosts, "Excluded institution"
        )
        require(institutions.setdefault(pid[:-3], name) == name, "Mixed institution")
        require(r["may_process"] == "yes" and r["may_redistribute"] == "no", "Permission mismatch")
        path = f"images/{pid}.png"
        data = images[path]
        with Image.open(io.BytesIO(data)) as im:
            require(im.format == "PNG" and im.n_frames == 1, "Invalid PNG")
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            pages[pid] = Page(
                run_id="fresh-holdout-v1",
                arm="S",
                page_hash=sha(data),
                source_sha256=sha(data),
                page_id=pid,
                page_index=0,
                image_path=path,
                width=im.width,
                height=im.height,
                dpi=round(im.info.get("dpi", (96,))[0]),
                transform=[1.0, 0.0, 0.0, 1.0, 0.0, 0.0],
            )
    require(len(set(institutions.values())) == 10, "Repeated institution")
    require(len(labels) == len({worker_id(r) for r in labels}) == 90, "Request count or duplicate")
    require(
        Counter(r["page_id"] for r in labels) == dict.fromkeys(expected, 3), "Requests per page"
    )
    tasks = []
    for r in labels:
        pid = r["page_id"]
        require(
            r["request_id"].strip() and identity(r["institution"]) == institutions[pid[:-3]],
            "Request mismatch",
        )
        require(r["currency"] == "INR" and r["table_title"].strip(), "Missing currency/title")
        if r["answerable"] == "yes":
            require(
                r["trap_type"] == "none" and campus_fee(r["gold_amount"]) is not None,
                "Invalid gold",
            )
        else:
            require(
                r["answerable"] == "no"
                and r["trap_type"] in TRAPS
                and not r["gold_amount"].strip(),
                "Invalid trap",
            )
        tasks.append(task(r, pages[pid]))
    for i in ids:
        group = [r for r in labels if r["page_id"][:-3] == i]
        require(
            Counter(r["trap_type"] for r in group) == {"none": 6, **dict.fromkeys(TRAPS, 1)},
            "Slice counts",
        )
    return sorted(tasks, key=lambda t: t["request_id"])


def main():
    licences, labels, images = merge()
    tasks = validate(licences, labels, images)
    requests = b"".join(
        (json.dumps(t, ensure_ascii=False, sort_keys=True) + "\n").encode() for t in tasks
    )
    data = {
        "requests.jsonl": requests,
        "gold_labels.csv": csv_bytes(labels, "request_id"),
        "licences.csv": csv_bytes(licences, "page_id"),
        WORKER: worker_zip({**images, "requests.jsonl": requests}),
    }
    pending = sorted({r["page_id"][:-3] for r in labels if r["checker_initials"] == PENDING})
    lock = dict(
        counts=dict(
            institutions=10,
            pngs=len(images),
            licences=len(licences),
            requests=len(tasks),
            answerable=60,
            traps=30,
            **dict.fromkeys(TRAPS, 10),
            excluded_overlap=0,
            missing_year=sum(not r["academic_year"] for r in labels),
        ),
        audit={PENDING: pending},
        sha256={name: sha(raw) for name, raw in data.items()},
        images=[dict(filename=Path(k).name, sha256=sha(v)) for k, v in sorted(images.items())],
        method="Frozen direct template uses row and column only. Structured scope includes supplied academic year in title. Opaque worker IDs. PNG is the source page, default DPI 96 if absent.",
    )
    if LOCK.exists():
        prior = json.loads(LOCK.read_bytes())
        lock["utc"] = prior["utc"]
        require(prior == lock, "Existing lock differs. Refusing to replace it.")
    else:
        lock["utc"] = datetime.now(timezone.utc).isoformat()
    (PRIVATE / "images").mkdir(parents=True, exist_ok=True)
    for name, raw in {**data, **images}.items():
        dest = PRIVATE / name
        if dest.exists():
            require(dest.read_bytes() == raw, "Conflicting private file " + name)
        else:
            dest.write_bytes(raw)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    if not LOCK.exists():
        with LOCK.open("x", encoding="utf8", newline="\n") as f:
            json.dump(lock, f, indent=2)
            f.write("\n")
    print(lock["counts"], lock["sha256"], lock["audit"])


if __name__ == "__main__":
    main()
