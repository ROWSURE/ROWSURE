"""Prepare two independent packets. Only anonymised, label-free jobs cross to the GPU."""

import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from rowsure.runner import jobs, digest, atomic, encode
from rowsure.adapters import amount


def inputs(root):
    work = list(jobs(root))
    if len(work) != 48 or len({p.page_hash for q, p in work}) != 48:
        raise ValueError("expected 48 different pages")
    return {q.request_id: (q, p) for q, p in work}


def worker_tasks(work):
    return [
        dict(
            id=uid,
            page_hash=p.page_hash,
            row=q.row,
            column=q.column,
            table_title=q.table_title,
            mode=q.mode,
        )
        for uid, (q, p) in sorted(work.items())
    ]


def worker_hash(root):
    return digest(encode(worker_tasks(inputs(root))))


def check_sources(mode, sources):
    if mode == "specific":
        if len(sources) != 1:
            raise ValueError("specific answers need one source")
    elif (
        mode != "common"
        or len(set(sources)) < 2
        or len({s.rsplit("/", 1)[0] for s in sources}) != 1
    ):
        raise ValueError("common answers need distinct columns in one table and row")


def packets(root):
    work = inputs(root)
    output = Path(root) / "review"
    output.mkdir(parents=True, exist_ok=True)
    for label in ("A", "B"):
        with ZipFile(output / f"{label}.zip", "x", ZIP_DEFLATED) as archive:
            tasks = []
            for uid in sorted(work, key=lambda x: digest((label + x).encode())):
                q, page = work[uid]
                archive.write(page.image_path, f"pages/{uid}.png")
                tasks.append(
                    dict(
                        id=uid,
                        page_hash=page.page_hash,
                        table=q.table_title,
                        row=q.row,
                        column=q.column,
                        mode=q.mode,
                        answerable=None,
                        value=None,
                        sources=[],
                        complete=None,
                    )
                )
            archive.writestr("labels.json", json.dumps(tasks, ensure_ascii=False, indent=2))
            archive.writestr("README.txt", INSTRUCTIONS)
    return output


INSTRUCTIONS = """Work independently. Inspect the full fictional UG semester table in INR on each PNG.
Keep the ID and hash. Set answerable and complete to true or false. Use complete only when the
requested scope and headings can be checked. Copy the literal amount as a string or null if
unanswerable. In sources list the relevant visible cells, for example ["ID/t1/r2/c1"].
Use the actual ID. Count tables from the top, body rows below headers and amount columns
after the row-label column, all starting at 1. Use [] when there is no cell. Record
all required cells for a common amount. Save labels.json privately. Do not view other
labels, the generator key, model outputs or OCR. Discuss conflicts only after both submit."""


def index(rows):
    out = {r["id"]: r for r in rows}
    if len(out) != len(rows):
        raise ValueError("duplicate label")
    return out


class Disagreements(ValueError):
    def __init__(self, ids):
        self.ids = ids
        super().__init__(f"adjudicate exactly these IDs: {ids}")


def lock(root, a, b, adjudication=None):
    import re

    work = inputs(root)
    if Path(a).samefile(b):
        raise ValueError("two submissions required")
    left, right = [index(json.loads(Path(x).read_bytes())) for x in (a, b)]
    settled = index(json.loads(Path(adjudication).read_bytes())) if adjudication else {}
    if set(left) != set(work) or set(right) != set(work):
        raise ValueError("missing or foreign IDs")
    rows = []
    conflicts = []
    for uid, (q, p) in work.items():

        def checked(row):
            if (row["page_hash"], row["table"], row["row"], row["column"], row["mode"]) != (
                p.page_hash,
                q.table_title,
                q.row,
                q.column,
                q.mode,
            ):
                raise ValueError("wrong page or task")
            ok, v, s, c = (row[k] for k in ("answerable", "value", "sources", "complete"))
            if (
                type(ok) is not bool
                or type(c) is not bool
                or type(s) is not list
                or not all(isinstance(x, str) for x in s)
                or len(set(s)) != len(s)
                or any(not re.fullmatch(uid + r"/t[1-9]\d*/r[1-9]\d*/c[1-9]\d*", x) for x in s)
            ):
                raise ValueError("invalid labels")
            if (
                ok
                and (not c or not s or type(v) is not str or amount(q.adapter, v) is None)
                or not ok
                and v is not None
            ):
                raise ValueError("answer/source disagreement")
            if ok:
                check_sources(q.mode, s)
            return dict(
                id=uid, page_hash=p.page_hash, answerable=ok, value=v, sources=sorted(s), complete=c
            )

        first, second = checked(left[uid]), checked(right[uid])
        if first != second:
            conflicts.append(uid)
            if uid not in settled:
                continue
            first = checked(settled[uid])
        rows.append(first)
    if set(conflicts) != set(settled):
        raise Disagreements(conflicts)
    out = Path(root) / "review" / "locked.json"
    out.parent.mkdir(exist_ok=True)
    payload = encode(
        dict(
            labels=rows,
            agreement=len(rows) - len(conflicts),
            adjudicated=conflicts,
            submissions=[digest(Path(x).read_bytes()) for x in (a, b, adjudication) if x],
            manifest=digest((Path(root) / "manifest.json").read_bytes()),
        )
    )
    with out.open("xb") as dst:
        dst.write(payload)
    return digest(payload)


def export(root):
    root = Path(root)
    work = inputs(root)
    lockbytes = (root / "review/locked.json").read_bytes()
    if json.loads(lockbytes)["manifest"] != digest((root / "manifest.json").read_bytes()):
        raise ValueError("manifest changed")
    manifest = worker_tasks(work)
    with ZipFile(root / "review/worker.zip", "x", ZIP_DEFLATED) as z:
        for uid, (q, p) in work.items():
            z.write(p.image_path, f"pages/{uid}.png")
        z.writestr("manifest.json", encode(manifest))
        z.writestr("lock.sha256", digest(lockbytes))


def verify_worker(root):
    import re

    tasks_hash = worker_hash(root)
    seal = (Path(root) / "lock.sha256").read_text()
    if not re.fullmatch("[0-9a-f]{64}", seal):
        raise ValueError("missing seal")
    return tasks_hash, seal


def infer(root, out, snapshot, block="block_json"):
    import platform
    import torch
    import transformers
    from rowsure.patram import hash_files, load, REVISION
    from rowsure.reader import PatramReader
    from rowsure.runner import batch

    tasks_hash, seal = verify_worker(root)
    hashes = hash_files(snapshot)
    reviewed = json.loads(Path("kaggle/reviewed_code_hashes.json").read_bytes())
    if (
        not reviewed
        or any(hashes.get(f) != d for f, d in reviewed.items())
        or any(f.endswith(".py") and f not in reviewed for f in hashes)
    ):
        raise ValueError("unreviewed snapshot code")
    model = load(snapshot)
    settings = dict(
        revision=REVISION,
        model_hash=digest(encode(hashes)),
        seal=seal,
        tasks_hash=tasks_hash,
        precision="fp16",
        python=platform.python_version(),
        torch=str(torch.__version__),
        transformers=transformers.__version__,
        devices=[torch.cuda.get_device_name(i) for i in range(2)],
        cuda=torch.version.cuda,
        system=platform.platform(),
        sample=False,
    )
    count = batch(PatramReader(*model, block=block), root, out, settings)
    if count != 96:
        raise ValueError("incomplete batch")
    atomic(
        Path(out) / "run.json",
        encode(
            dict(
                settings=settings,
                block=block,
                reads=digest((Path(out) / "reads.json").read_bytes()),
            )
        ),
    )
    return count
