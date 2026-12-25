"""Generate freeze.json for the Phase 3 freeze-v1 milestone."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rowsure.freeze import build_freeze_record, seal_gold  # noqa: E402
from rowsure.runner import atomic, encode  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--shipped-arm", required=True, choices=["S", "U", "I", "F"])
    p.add_argument("--gold-sha256", default=None)
    p.add_argument("--gold", type=Path, default=None)
    p.add_argument("--calibration", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("freeze.json"))
    p.add_argument("--reported-runtime", type=Path)
    p.add_argument("--protocol", type=Path)
    p.add_argument("--manifests", type=Path)
    args = p.parse_args()

    if args.gold is not None:
        digest = seal_gold(json.loads(args.gold.read_text(encoding="utf-8")))["sha256"]
    elif args.gold_sha256:
        digest = args.gold_sha256
    else:
        p.error("provide --gold-sha256 or --gold")

    cal = (
        json.loads(args.calibration.read_text(encoding="utf-8"))
        if args.calibration is not None
        else None
    )
    record = build_freeze_record(
        shipped_arm=args.shipped_arm,
        gold_sha256=digest,
        calibration_scores=cal,
        reported_runtime=json.loads(args.reported_runtime.read_bytes()) if args.reported_runtime else None,
        protocol=json.loads(args.protocol.read_bytes()) if args.protocol else None,
        manifests=json.loads(args.manifests.read_bytes()) if args.manifests else None,
    )
    atomic(args.out, encode(record))
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
