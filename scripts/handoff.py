"""Offline Phase 2 coordinator. Never contacts a model or a hosted service."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rowsure import metrics, pilot
from rowsure.contracts import Read, Witness
from rowsure.patram import REVISION
from rowsure.runner import digest, encode


def audit(root, ocr):
    work = pilot.inputs(root)
    if any(q.mode != "specific" for q, _ in work.values()):
        raise ValueError("Only the named-column pilot belongs in this run")
    data = json.loads(ocr.read_bytes())
    if set(data) != set(work):
        raise ValueError("Missing or foreign OCR records")
    for uid, (q, page) in work.items():
        w = Witness.model_validate(data[uid]["witness"])
        if (w.page_hash, w.run_id) != (page.page_hash, q.run_id):
            raise ValueError("OCR does not match this batch")
    return work


def make_pack(destination):
    from scripts.build_phase2_notebook import access_notebook, build

    books = {"access_check.ipynb": access_notebook(), "phase2.ipynb": build()}
    files = {"START-HERE.md": Path("docx/Operator.md").read_bytes()}
    for name, expected in books.items():
        raw = (Path("kaggle") / name).read_bytes()
        if json.loads(raw) != expected or any(cell.get("outputs") for cell in expected["cells"]):
            raise ValueError("Rebuild clean notebooks first")
        files[name] = raw
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(destination, "x", ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    with ZipFile(destination) as z:
        if {name: z.read(name) for name in z.namelist()} != files:
            raise ValueError("Damaged handoff")
    print("Share only this setup pack now", destination)


def prepare(root, ocr):
    work = audit(root, ocr)
    review = root / "review"
    a, b, fix = [review / f"{k}.json" for k in ("A", "B", "resolved")]
    if not a.exists() or not b.exists():
        raise ValueError(
            "Waiting for independent submissions "
            + ", ".join(p.name for p in [a, b] if not p.exists())
        )
    lock = review / "locked.json"
    if not lock.exists():
        try:
            pilot.lock(root, a, b, fix if fix.exists() else None)
        except pilot.Disagreements as exc:
            target = review / "disputes.json"
            choices = [pilot.index(json.loads(f.read_bytes())) for f in (a, b)]
            conflicts = [
                dict(id=uid, page=f"pages/{uid}.png", A=choices[0][uid], B=choices[1][uid])
                for uid in exc.ids
            ]
            if not target.exists() or target.read_bytes() != encode(conflicts):
                with target.open("xb") as f:
                    f.write(encode(conflicts))
            raise ValueError(
                "Adjudicate the IDs in disputes.json. Save one complete row per ID in resolved.json."
            ) from exc
    seal = lock.read_bytes()
    info = json.loads(seal)
    if info["submissions"] != [digest(f.read_bytes()) for f in [a, b, fix] if f.exists()] or info[
        "manifest"
    ] != digest((root / "manifest.json").read_bytes()):
        raise ValueError("Inputs changed after locking")
    packet = review / "worker.zip"
    if not packet.exists():
        pilot.export(root)
    with ZipFile(packet) as z:
        names = {"manifest.json", "lock.sha256"} | {f"pages/{uid}.png" for uid in work}
        if (
            len(z.namelist()) != len(names)
            or set(z.namelist()) != names
            or z.read("lock.sha256").decode() != digest(seal)
            or z.read("manifest.json") != encode(pilot.worker_tasks(work))
        ):
            raise ValueError("Invalid worker archive")
        for uid, (_, page) in work.items():
            if digest(z.read(f"pages/{uid}.png")) != page.page_hash:
                raise ValueError("Changed worker image")
    print("Agreed before adjudication", info["agreement"], "of 48")
    print("Send privately", packet)
    return packet


def unpack(result, target, root):
    with ZipFile(result) as z:
        if (
            sorted(z.namelist()) != ["reads.json", "run.json"]
            or sum(i.file_size for i in z.infolist()) > 64 * 1024 * 1024
        ):
            raise ValueError("Return only reads.json and run.json in the results ZIP")
        raw = z.read("reads.json")
        run = z.read("run.json")
    meta = json.loads(run)
    settings = meta["settings"]
    if (
        meta["reads"] != digest(raw)
        or meta["block"] != "block_json"
        or settings["revision"] != REVISION
    ):
        raise ValueError("Wrong model, changed reads or wrong prompt variant")
    if settings["seal"] != digest((root / "review/locked.json").read_bytes()) or settings[
        "tasks_hash"
    ] != pilot.worker_hash(root):
        raise ValueError("Wrong batch or label seal")
    if (
        settings["precision"] != "fp16"
        or settings["sample"] is not False
        or len(settings["devices"]) != 2
        or not all("T4" in d for d in settings["devices"])
    ):
        raise ValueError("Unexpected inference settings")
    records = [Read.model_validate(x) for x in json.loads(raw)]
    expected = {(uid, arm) for uid in pilot.inputs(root) for arm in ("B0", "B1")}
    if len(records) != 96 or {(r.request_id, r.arm) for r in records} != expected:
        raise ValueError("Need exactly one B0 and one B1 record for each page")
    for r in records:
        if r.origin != "model" or r.prompt_id != ("direct" if r.arm == "B0" else "block_json"):
            raise ValueError("Wrong origin or prompt")
        if not r.fault and (not r.raw_text or not r.raw_text.strip()):
            raise ValueError("Missing raw model output")
    for name, content in [("reads.json", raw), ("run.json", run)]:
        with (target / name).open("xb") as f:
            f.write(content)
    return records


def report(summary, records, truth):
    gate = summary["gate"]
    arms = summary["arms"]
    lines = [
        "# RowSure / P4 pilot review",
        "",
        f"48 named-column requests, 96 records. Readers agreed on {truth['agreement']}/48 before adjudication. We resolved {len(truth['adjudicated'])} differences.",
        "",
        "| Arm | Accepted | Wrong | Review | Abstain | Correct yield | Correct with source | Recorded seconds |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, m in arms.items():
        joint = "n/a" if arm in {"B0", "B1"} else m["joint_correct"]
        lines.append(
            f"| {arm} | {m['accepted']} | {m['wrong']} | {m['reviewed']} | {m['abstained']} | {m['correct_yield']:.1%} | {joint} | {m['seconds']:.1f} |"
        )
    faults = Counter((r.arm, r.fault.code) for r in records if r.fault)
    details = (
        ", ".join(f"{a} {code} ({count})" for (a, code), count in sorted(faults.items())) or "none"
    )
    lines += [
        "",
        f"Faults recorded — {details}. B1 lost {summary['direct_correct_lost']} correct B0 answers. The B1 errors span {gate['model_error_parents']} parents.",
        "",
        f"**Inventory — {gate['inventory']}.** It blocked {gate['blocked']} wrong releases across {gate['blocked_parents']} parents and lost {gate['lost']} correct releases.",
        "",
        "**Common mode — hold.** This batch contains no common questions. Keep the supplement separate.",
        "",
        f"F released {arms['F']['accepted'] - arms['F']['wrong']} correct values and {arms['F']['wrong']} wrong. OCR alone released {arms['O']['accepted'] - arms['O']['wrong']} correct and {arms['O']['wrong']} wrong. Compare review workload before attributing gains.",
        "",
        "Shared model and OCR times overlap. Inspect ledger.json for per-item outcomes and summary.json for rates. Review faults and scope before any promotion.",
    ]
    if any(not any(r.arm == a and not r.fault for r in records) for a in ("B0", "B1")):
        lines.insert(
            2,
            "**Invalid comparison. An entire model arm failed. Hold both decisions and investigate.**",
        )
    return "\n".join(lines) + "\n"


def collect(root, ocr, result, destination):
    audit(root, ocr)
    if destination.exists():
        raise FileExistsError(
            "A previous evaluation exists. Preserve it and choose a new output folder."
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as td:
        working = Path(td)
        records = unpack(result, working, root)
        out = working / "evaluation"
        metrics.freeze(root, working, ocr, out)
        summary = metrics.score(root, out)
        truth = json.loads((root / "review/locked.json").read_bytes())
        (out / "P4.md").write_text(report(summary, records, truth), encoding="utf8")
        (out / "return.sha256").write_text(digest(result.read_bytes()), encoding="ascii")
        out.rename(destination)
    print("Private report", destination / "P4.md")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=["check", "pack", "prepare", "collect"])
    p.add_argument("--root", type=Path, default=Path("private/pilot"))
    p.add_argument("--ocr", type=Path, default=Path("private/main-linux-fast/witnesses.json"))
    p.add_argument("--result", type=Path, default=Path("private/RowSure-Results.zip"))
    p.add_argument("--out", type=Path, default=Path("private/phase2-live"))
    p.add_argument("--pack", type=Path, default=Path("private/RowSure-Operator.zip"))
    a = p.parse_args()
    if a.step == "pack":
        make_pack(a.pack)
    elif a.step == "check":
        print("Verified pilot pages with matching OCR", len(audit(a.root, a.ocr)))
        for f in ("A.json", "B.json", "locked.json", "worker.zip"):
            print(f, "present" if (a.root / "review" / f).is_file() else "pending")
    elif a.step == "prepare":
        prepare(a.root, a.ocr)
    else:
        collect(a.root, a.ocr, a.result, a.out)


if __name__ == "__main__":
    main()
