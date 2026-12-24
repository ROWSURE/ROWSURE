"""Development wiring only. Explicitly injected reads cannot enter the model scorer."""

import argparse
import sys
import json
from pathlib import Path
from collections import Counter
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rowsure.arms import replay, ARMS
from rowsure.runner import jobs, atomic, encode
from rowsure.contracts import Read, Witness, ReadCell
from rowsure.locate import locate


def main(root, folder):
    config = yaml.safe_load(Path("configs/policy.yaml").read_text())
    records = json.loads((folder / "witnesses.json").read_bytes())
    counts = {a: Counter() for a in ARMS}
    stats = Counter()
    results = []
    groups = {}
    manifest = {m["id"]: m for m in json.loads((root / "manifest.json").read_bytes())}
    for q, p in jobs(root):
        uid = q.request_id
        row = records[uid]
        w = locate(p, Witness.model_validate(row["witness"]))
        stats["pages"] += 1
        stats["read"] += w.status == "read"
        stats["tables"] += len(w.tables)
        stats["flagged_pages"] += any(t.flags for t in w.tables)
        for t in w.tables:
            stats.update(t.flags)
        layout = json.loads((root / "records" / f"{uid}.json").read_bytes())
        if len(layout["tables"]) != len(w.tables):
            stats["table_mismatch"] += 1
        else:
            stats["column_count_mismatch"] += any(
                len(src["columns"]) != t.n_cols_rules for src, t in zip(layout["tables"], w.tables)
            )
        table = layout["tables"][layout["target_table"]]
        target = next((r for r in table["rows"] if r["label"] == q.row), None)
        primary = None
        if target:
            if q.mode == "common":
                # A deliberately overconfident proposal even for blanks and dissent.
                primary = next((v for v in target["values"] if v is not None), None)
            else:
                primary = target["values"][table["columns"].index(q.column)]
        cells = (
            [
                ReadCell(column=c, raw=v, note=None)
                for c, v in zip(table["columns"], target["values"])
            ]
            if target
            else []
        )
        fake = Read(
            arm="B1",
            run_id=q.run_id,
            request_id=uid,
            page_hash=q.page_hash,
            origin="injected",
            prompt_id="generator-echo",
            row=q.row,
            column=q.column,
            title=q.table_title,
            basis=q.basis,
            currency=q.currency,
            cells=cells,
            primary=primary,
            status="ok" if target else "absent",
        )
        reads = {"B1": fake, "B0": fake.model_copy(update={"arm": "B0"})}
        outcomes = replay(q, p, reads, w, config)
        for a, d in outcomes.items():
            counts[a][d.status] += 1
        if q.mode == "common":
            m = manifest[uid]
            group = "parent" if m["kind"] == "parent" else m["relation"]
            groups.setdefault(group, Counter())[outcomes["F"].status] += 1
        results.append(
            dict(
                id=uid,
                origin="injected",
                decisions={a: d.model_dump() for a, d in outcomes.items()},
            )
        )
    if len(results) != 48:
        raise ValueError("requires full pilot")
    summary = dict(
        kind="injected development wiring only", layout=stats, counts=counts, common_F=groups
    )
    atomic(folder / "injected-diagnostic.json", encode(dict(summary=summary, rows=results)))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("private/pilot"))
    parser.add_argument("--out", type=Path, default=Path("private/phase2"))
    args = parser.parse_args()
    main(args.root, args.out)
