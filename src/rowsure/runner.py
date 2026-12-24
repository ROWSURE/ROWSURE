"""Single-writer job. Cache one validated record at a time, then publish the complete batch."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from PIL import Image
from rowsure.contracts import Page, Request, Read, Witness, Fault


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    Path(tmp.name).replace(path)


def jobs(root):
    root = Path(root)
    manifest = json.loads((root / "manifest.json").read_bytes())
    seen = set()
    for m in manifest:
        uid = m["id"]
        if uid in seen or not uid.isalnum() or not uid.isascii():
            raise ValueError("invalid or duplicate ID")
        seen.add(uid)
        path = root / "pages" / (uid + ".png")
        sha = digest(path.read_bytes())
        if sha != m["page_hash"]:
            raise ValueError("changed page")
        meta = dict(run_id="pilot-v1", page_hash=sha, page_id=uid, arm="F")
        with Image.open(path) as im:
            page = Page(
                **meta,
                width=im.width,
                height=im.height,
                source_sha256=sha,
                page_index=0,
                dpi=96,
                transform=[1.0, 0.0, 0.0, 1.0, 0.0, 0.0],
                image_path=str(path),
            )
        q = Request(
            **meta,
            adapter="campus_fee",
            mode=m.get("mode", "specific"),
            programme="UG",
            request_id=uid,
            basis="semester",
            currency="INR",
            row=m["row"],
            column=m["column"],
            table_title=m["table_title"],
            is_table_crop=False,
        )
        yield q, page


def cached(reader, q, page, arm, settings, root):
    if (
        arm not in ("B0", "B1")
        or digest(Path(page.image_path).read_bytes()) != q.page_hash
        or (q.page_hash, q.run_id, q.page_id) != (page.page_hash, page.run_id, page.page_id)
    ):
        raise ValueError("provenance")
    prompt = getattr(reader, "direct", "direct") if arm == "B0" else reader.block
    spec = dict(
        request=q.model_dump(),
        image=q.page_hash,
        arm=arm,
        settings=settings,
        cap=reader.cap,
        prompt=digest((reader.prompt_dir / (prompt + ".txt")).read_bytes()),
        prompt_id=prompt,
        code={
            f: digest(Path(__file__).with_name(f).read_bytes())
            for f in ("reader.py", "patram.py", "runner.py", "table_html.py")
        },
    )
    key = digest(encode(spec))
    path = Path(root) / "cache" / (key + ".json")
    if path.exists():
        row = json.loads(path.read_bytes())
        if row["key"] != key or row["checksum"] != digest(encode(row["read"])):
            raise ValueError("damaged cache")
        r = Read.model_validate(row["read"])
    else:
        try:
            r = reader.read(page, q, arm)
        except (TimeoutError, ValueError, RuntimeError) as exc:
            r = Read(
                run_id=q.run_id,
                request_id=q.request_id,
                arm=arm,
                page_hash=q.page_hash,
                prompt_id=prompt,
                origin="model",
                status="fault",
                fault=Fault(code=type(exc).__name__),
            )
    if (r.request_id, r.run_id, r.arm, r.page_hash, r.prompt_id) != (
        q.request_id,
        q.run_id,
        arm,
        q.page_hash,
        prompt,
    ):
        raise ValueError("read provenance")
    record = r.model_dump()
    if not path.exists():
        atomic(path, encode(dict(key=key, spec=spec, read=record, checksum=digest(encode(record)))))
    return r


def batch(reader, root, out, settings):
    results = []
    for q, page in jobs(root):
        for arm in ("B0", "B1"):
            results.append(cached(reader, q, page, arm, settings, out).model_dump())
    if not results:
        raise ValueError("empty input")
    atomic(Path(out) / "reads.json", encode(results))
    return len(results)


def cpu(root, out, tessdata="private/tessdata"):
    from rowsure.locate import extract
    import yaml
    import time

    expected = yaml.safe_load(Path("configs/scope.yaml").read_text())["ocr"]["traineddata_sha256"][
        "eng"
    ]
    if digest((Path(tessdata) / "eng.traineddata").read_bytes()) != expected:
        raise ValueError("unverified OCR data")
    records = {}
    for q, page in jobs(root):
        start = time.perf_counter()
        witness = extract(page, tessdata=tessdata)
        Witness.model_validate(witness.model_dump())
        records[q.request_id] = dict(
            witness=witness.model_dump(), seconds=time.perf_counter() - start
        )
        print(
            len(records),
            q.request_id,
            witness.status,
            [(t.title_text, t.n_cols_rules, t.n_cols_gutters, t.flags) for t in witness.tables],
            flush=True,
        )
    atomic(Path(out) / "witnesses.json", encode(records))
