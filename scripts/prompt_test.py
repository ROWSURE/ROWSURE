"""Build the prompt-test pack, then score the results returned from Kaggle.

  python scripts/prompt_test.py pack
  python scripts/prompt_test.py score --results private/RowSure-Prompt-Results.zip
"""

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from evaluate import _eval_row  # noqa: E402
from rowsure import arms  # noqa: E402
from rowsure.adapters import amount, key as norm  # noqa: E402
from rowsure.contracts import Gold, Read, ReadCell, Witness  # noqa: E402
from rowsure.prompt_test import VARIANTS, load_tasks  # noqa: E402
from rowsure.runner import atomic, digest, encode  # noqa: E402

CONTROL = "block_json"
CODE = ("src/rowsure", "prompts", "requirements-gpu.lock", "kaggle/reviewed_code_hashes.json",
        "configs/scope.yaml")


def pack(root):
    from generator.prompt_pages import make_batch

    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args])

    if git("status", "--porcelain", "--", *CODE).strip():
        raise SystemExit("Commit the worker code first, so the pack matches one commit.")
    tasks, _ = make_batch(root)
    target = root / "RowSure-Prompt-Test-Dataset.zip"
    with ZipFile(target, "x", ZIP_DEFLATED) as z:
        for path in sorted((root / "worker").rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(root / "worker").as_posix())
        for name in git("ls-files", "-z", "--", *CODE).decode().split("\0"):
            if name:
                z.writestr(f"code/{name}", git("show", f"HEAD:{name}"))
        z.writestr("code/COMMIT", git("rev-parse", "HEAD").decode().strip())
    print(f"{len(tasks)} requests packed in {target}")


def judge(read, item, q):
    """Score what the model read, before any OCR check."""
    gold = item["gold"]
    released = read.status == "ok" and amount(q.adapter, read.primary) is not None
    right = released and gold["answerable"] and amount(q.adapter, read.primary) == amount(q.adapter, gold["value"])
    truth = item["row_values"]
    full = truth is not None and (
        [(norm(c.column), amount(q.adapter, c.raw)) for c in read.cells]
        == [(norm(c), amount(q.adapter, v)) for c, v in zip(item["columns"], truth)]
    )
    return dict(right=bool(right), wrong=released and not right, full=full,
                absent=read.status == "absent" and truth is None, fault=read.fault is not None,
                cap=bool(read.hit_cap))


def perfect(q, item):
    """The read an ideal model would return. It shows the ceiling set by OCR and layout checks."""
    values = item["row_values"]
    return Read(run_id=q.run_id, page_hash=q.page_hash, arm="B1", request_id=q.request_id,
                prompt_id="perfect", origin="injected", title=q.table_title, row=q.row, column=q.column,
                basis=q.basis, currency=q.currency, primary=item["gold"]["value"],
                status="ok" if item["gold"]["answerable"] else "absent" if values is None else "unclear",
                cells=[ReadCell(column=c, raw=v, note=None) for c, v in zip(item["columns"], values or [])])


def pick_prompt(reading):
    """Section 7: replace the JSON prompt with 3+ more correct, or within 1 with fewer faults."""
    base = reading[CONTROL]
    n = base["requests"]
    allowed = []
    for name, r in reading.items():
        if VARIANTS[name][0] != "B1" or name == CONTROL:
            continue
        gain = r["right"] - base["right"]
        too_slow = r["seconds"] > 1.5 * base["seconds"]
        if (gain >= 3 or gain >= -1 and r["fault"] < base["fault"]) and not (
            name == "block_html" and (too_slow or r["cap"] > 5 * n / 48)
        ):
            allowed.append(name)
    return max(allowed, key=lambda x: (reading[x]["right"], -reading[x]["fault"]), default=CONTROL)


def warnings(chosen, reading, arm_tables):
    """Flag what the section 7 prompt rule cannot see: wrong answers and unusable rows."""
    out = []
    others = [n for n in reading if VARIANTS[n][0] == "B1" and n != chosen]
    safer = [n for n in others if reading[n]["wrong"] < reading[chosen]["wrong"]]
    if safer:
        out.append(f"{chosen} gives more wrong answers than {', '.join(safer)}.")
    if arm_tables:
        def net(name):
            return max(t["right"] - 5 * t["wrong"] for a, t in arm_tables[name].items() if a != "O")

        better = [n for n in others if net(n) >= net(chosen) + 3]
        if better:
            out.append(f"The checked arms do better with {', '.join(better)} than with {chosen}. "
                       "The team should decide before calibration.")
    return out


def score(root, results, out):
    pairs, tasks_hash = load_tasks(root / "worker")
    truth = {k["gold"]["request_id"]: k for k in json.loads((root / "key/key.json").read_bytes())}
    with ZipFile(results) as z:
        run = json.loads(z.read("run.json"))
        reads = {v: [Read.model_validate(r) for r in json.loads(z.read(f"reads_{v}.json"))] for v in VARIANTS}
        ocr = json.loads(z.read("witnesses.json")) if "witnesses.json" in z.namelist() else None
    if run["settings"]["tasks_sha256"] != tasks_hash:
        raise ValueError("results come from a different page pack")
    tasks = {q.request_id: (q, p) for q, p in pairs}
    reading, layouts = {}, {}
    for name, rows in reads.items():
        if len(rows) != len(tasks) or {r.request_id for r in rows} != tasks.keys():
            raise ValueError(f"missing or duplicate reads for {name}")
        if any(r.prompt_id != name or r.origin != "model" or r.page_hash != tasks[r.request_id][0].page_hash
               for r in rows):
            raise ValueError(f"foreign read for {name}")
        total, by_layout = Counter(), {}
        for r in rows:
            item = truth[r.request_id]
            marks = judge(r, item, tasks[r.request_id][0])
            total.update(marks)
            by_layout.setdefault(item["layout"], Counter()).update(marks)
        # One HTML call serves every request on its page.
        calls = {r.page_hash if name == "block_html" else r.request_id: r.elapsed_seconds or 0 for r in rows}
        reading[name] = dict(requests=len(rows), calls=len(calls), seconds=round(sum(calls.values()), 1),
                             **{k: total[k] for k in ("right", "wrong", "full", "absent", "fault", "cap")})
        layouts[name] = by_layout
    chosen = pick_prompt(reading)
    report = dict(
        scope="Exploratory development test. Generator key, no human labels. Not for calibration or blind claims.",
        answerable=sum(t["gold"]["answerable"] for t in truth.values()),
        rows_printed=sum(t["row_values"] is not None for t in truth.values()),
        rows_missing=sum(t["row_values"] is None for t in truth.values()),
        reading=reading, by_layout=layouts, prompt_by_section_7=chosen,
    )
    if ocr is not None:
        policy = yaml.safe_load((ROOT / "configs/policy.yaml").read_text(encoding="utf-8"))
        by = {v: {r.request_id: r for r in rows} for v, rows in reads.items()}
        by["perfect"] = {uid: perfect(tasks[uid][0], truth[uid]) for uid in tasks}
        report["arms"] = {}
        for name in ("perfect", *(v for v in VARIANTS if VARIANTS[v][0] == "B1")):
            report["arms"][name] = table = {}
            for arm in ("O", "S", "U", "I", "F"):
                counts, reasons = Counter(), Counter()
                for uid, (q, p) in tasks.items():
                    own = {"arm": arm}
                    w = Witness.model_validate(ocr[p.page_id]["witness"]).model_copy(update=own)
                    d = arms.run(q.model_copy(update=own), p.model_copy(update=own),
                                 {"B0": by["direct"][uid], "B1": by[name][uid]}, w, arm, policy)
                    row = _eval_row(d, Gold.model_validate(truth[uid]["gold"]), q)
                    counts.update({"right": row["correct"], "wrong": row["wrong"], d.status: 1})
                    if d.status == "REVIEW":
                        reasons.update(d.reasons)
                table[arm] = dict(right=counts["right"], wrong=counts["wrong"], review=counts["REVIEW"],
                                  abstain=counts["ABSTAIN"], reasons=dict(reasons.most_common(4)))
    report["warnings"] = warnings(chosen, reading, report.get("arms"))
    report["results_sha256"] = digest(Path(results).read_bytes())
    atomic(out, encode(report))
    show(report)
    return report


def show(report):
    print(report["scope"])
    print(f"\nReading: {report['answerable']} answerable, {report['rows_printed']} printed rows, "
          f"{report['rows_missing']} missing rows")
    print(f"{'prompt':<23}{'right':>6}{'wrong':>6}{'full row':>9}{'absent':>7}{'faults':>7}{'calls':>6}{'seconds':>8}")
    for name, r in report["reading"].items():
        print(f"{name:<23}{r['right']:>6}{r['wrong']:>6}{r['full']:>9}{r['absent']:>7}{r['fault']:>7}"
              f"{r['calls']:>6}{r['seconds']:>8}")
    print(f"\nPrompt chosen by the section 7 rule: {report['prompt_by_section_7']}")
    for text in report["warnings"]:
        print(f"CHECK: {text}")
    if "arms" not in report:
        print("No OCR in the results, so the arms could not be checked.")
        return
    print("\nReleases by arm, right/wrong ('perfect' is the ceiling set by OCR and layout)")
    for name, table in report["arms"].items():
        print(f"{name:<23}" + "".join(f"{a} {t['right']}/{t['wrong']:<6}" for a, t in table.items()))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["pack", "score"])
    p.add_argument("--root", type=Path, default=Path("private/prompt-test"))
    p.add_argument("--results", type=Path, default=Path("private/RowSure-Prompt-Results.zip"))
    p.add_argument("--out", type=Path, default=Path("private/prompt-test/report.json"))
    args = p.parse_args()
    if args.step == "pack":
        pack(args.root)
    else:
        score(args.root, args.results, args.out)


if __name__ == "__main__":
    main()
