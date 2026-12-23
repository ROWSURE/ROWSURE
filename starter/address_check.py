"""Independent diagnostic for Proposal B. This does not invoke any supplied code or Patram.

Run python -I address_check.py PATH_TO_EXTRACTED_LAB from an independent directory.
The folder must contain shapes.npz, inputs, eval, holdout, reference and second.
Uses only the original synthetic data and the volunteer team's supplied CPU decisions.
Keep this file outside the extracted folder. Requires Pillow and NumPy.
"""
import argparse
import hashlib
import json
import platform
from collections import Counter
from pathlib import Path

import numpy as np
import PIL
from PIL import Image

WORDS = ("IMPORT", "EXPORT", "PRESENT", "PREVIOUS", "UNITS")


def centers(active):
    runs = np.split(np.flatnonzero(active), np.flatnonzero(np.diff(np.flatnonzero(active)) > 1) + 1)
    return [int((r[0] + r[-1]) // 2) for r in runs if r.size]


def read_label(gray, library):
    mask = gray < 155
    if mask[:2].any() or mask[-2:].any() or mask[:, :2].any() or mask[:, -2:].any():
        return "?"
    y, x = np.nonzero(mask)
    if y.size < 12 or np.ptp(y) < 9 or np.ptp(x) < 1:
        return "?"
    patch = mask[y.min():y.max()+1, x.min():x.max()+1].astype("uint8")
    img = Image.fromarray(255*patch).resize((92, 20), Image.Resampling.BILINEAR)
    distances = np.mean(np.abs(library - np.asarray(img, dtype="float32")/255), axis=(2, 3)).min(1)
    first, second = np.argsort(distances)[:2]
    if distances[first] <= 0.25 and distances[second]-distances[first] >= 0.009:
        return WORDS[first]
    return "?"


def address(pixels, library):
    y = centers((pixels < 155).mean(axis=1) > 0.60)
    if len(y) != 4 or min(np.diff(y)) < 40:
        return None
    x = centers((pixels[y[0]:y[-1]] < 155).mean(axis=0) > 0.90)
    if len(x) != 5 or min(np.diff(x)) < 88:
        return None

    def read(row, col):
        return read_label(pixels[y[row]+5:y[row+1]-4, x[col]+5:x[col+1]-4], library)

    headers = [read(0,j) for j in (1,2,3)]
    roles = [read(i,0) for i in (1,2)]
    if sorted(headers) != sorted(WORDS[2:]) or sorted(roles) != sorted(WORDS[:2]):
        return None
    return roles.index("IMPORT")+1, headers.index("PRESENT")+1


def rows(path):
    return [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]


def by_id(records):
    index = {r["id"]:r for r in records}
    if len(records) != len(index):
        raise ValueError("duplicate IDs")
    return index


def diagnostic(source, reference, library):
    inputs = source / "inputs"
    found = {}
    for uid, r in by_id(rows(inputs / "requests.jsonl")).items():
        if len(uid) != 15 or any(c not in "0123456789abcdef" for c in uid):
            raise ValueError("unexpected ID")
        image_path = inputs / (uid + ".png")
        if hashlib.sha256(image_path.read_bytes()).hexdigest() != r["sha256"]:
            raise ValueError("image digest mismatch")
        with Image.open(image_path) as img:
            found[uid] = address(np.asarray(img.convert("L")), library)
    # Join the keys only after all addresses have been predicted.
    truth = by_id(rows(source / "eval" / "key.jsonl"))
    events = rows(reference / "events.jsonl")
    role = by_id([r for r in events if r["case"] == "wrong_role"])
    faith = by_id([r for r in events if r["case"] == "faithful"])
    if not (truth.keys() == found.keys() == role.keys() == faith.keys()):
        raise ValueError("unmatched IDs")
    counts = Counter()
    for uid, pos in found.items():
        k = truth[uid]
        right, reverse = (k["row"],k["col"]), (3-k["row"],k["col"])
        veto = pos is not None and pos != reverse
        old = role[uid]["dual"] == "review"
        counts["no_address"] += pos is None
        counts["correct_address"] += pos == right
        counts["old_vetoes_on_reversal"] += old
        counts["vetoes_after_adding_address"] += old or veto
        counts["additional_faithful_holds"] += (
            faith[uid]["dual"] == "accept" and pos is not None and pos != right
        )
    counts["pages"] = len(found)
    counts["parents"] = len({r["group"] for r in truth.values()})
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    root = parser.parse_args().lab
    with np.load(root / "shapes.npz", allow_pickle=False) as bank:
        labels = bank["words"]
    print(json.dumps({
        "scope": "constructed reversals only, no model measurements",
        "environment": [platform.python_version(), np.__version__, PIL.__version__],
        "development": diagnostic(root, root/"reference", labels),
        "second": diagnostic(root/"holdout", root/"second", labels)
    }, indent=2))
