"""Check custodian-supplied, redacted source lineage without loading held-out pages."""

from pathlib import Path
from collections import Counter
import json
import re
import sys


def validate(rows):
    owners = {}
    seen = set()
    if not rows:
        raise ValueError("no records")
    for i, row in enumerate(rows):
        split = row["split"]
        if split not in ("development", "calibration", "blind", "public", "stress"):
            raise ValueError(f"bad split at {i}")
        if not re.fullmatch("[0-9a-f]{64}", row["sha256"]) or row["may_process"] is not True:
            raise ValueError(f"unapproved source at {i}")
        if row["cloud"] and row["may_use_on_cloud"] is not True:
            raise ValueError("cloud not allowed")
        if row["publish"] and row["may_redistribute"] is not True:
            raise ValueError("redistribution not allowed")
        pair = (row["sha256"], row["page"])
        if pair in seen:
            raise ValueError("duplicate page")
        seen.add(pair)
        for field in ("institution", "template", "near_duplicate", "sha256", "parent"):
            value = row[field].strip().casefold()
            if not value or owners.setdefault((field, value), split) != split:
                raise ValueError(f"missing or leaked {field} at {i}")
    return dict(Counter(r["split"] for r in rows))


if __name__ == "__main__":
    print(validate(json.loads(Path(sys.argv[1]).read_bytes())))
