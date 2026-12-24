"""RowSure phase 2 commands. Run from the repository root."""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def main():
    from rowsure import pilot, runner

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "step", choices=["packets", "lock", "export", "cpu", "gpu", "freeze", "score", "audit"]
    )
    p.add_argument("--root", type=Path, default=Path("private/pilot"))
    p.add_argument("--out", type=Path, default=Path("private/phase2"))
    p.add_argument("--worker", type=Path, default=Path("private/worker"))
    p.add_argument("--snapshot", type=Path)
    p.add_argument("--block", choices=["block_json", "block_table"], default="block_json")
    p.add_argument("--adjudication", type=Path)
    p.add_argument("--traps-passed", action="store_true")
    args = p.parse_args()
    root, out = args.root, args.out
    if args.step == "packets":
        print(pilot.packets(root))
    elif args.step == "lock":
        print(pilot.lock(root, root / "review/A.json", root / "review/B.json", args.adjudication))
    elif args.step == "export":
        pilot.export(root)
    elif args.step == "cpu":
        runner.cpu(root, out)
    elif args.step == "gpu":
        if not args.snapshot:
            p.error("provide --snapshot")
        print(pilot.infer(root, args.worker, args.snapshot, args.block))
    elif args.step == "audit":
        from collections import Counter

        records = json.loads((out / "witnesses.json").read_bytes())
        stats = Counter()
        for q, page in runner.jobs(root):
            w = records[q.request_id]["witness"]
            stats["pages"] += 1
            stats["ocr_read"] += w["status"] == "read"
            stats["tables"] += len(w["tables"])
            stats["any_flags"] += any(t["flags"] for t in w["tables"])
            stats["no_table"] += not w["tables"]
            for t in w["tables"]:
                stats.update(t["flags"])
        print(json.dumps(stats, indent=2))
    else:
        from rowsure import metrics

        if args.step == "freeze":
            metrics.freeze(root, args.worker, out / "witnesses.json", out)
        else:
            print(json.dumps(metrics.score(root, out, args.traps_passed), indent=2))


if __name__ == "__main__":
    main()
