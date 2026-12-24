"""Optional development supplement for common-column requests, never a replacement for the first batch."""

import argparse
import hashlib
import json
from pathlib import Path
from random import Random
from PIL import Image, ImageDraw, ImageFont


def make_batch(root, font="arial.ttf", seed=8241):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    for folder in ("pages", "records"):
        (root / folder).mkdir()
    rng = Random(seed)
    manifest = []
    title = "Table B UG fees"
    body = ImageFont.truetype(font, 27)
    heading = ImageFont.truetype(font, 31)
    for index in range(24):
        count = 2 + index // 8
        parent = hashlib.sha256(f"common/{seed}/{index}".encode()).hexdigest()[:16]
        family = f"common-{count}"
        cols = [f"Plan {chr(65 + j)}" for j in range(count)]
        rows = ["Deposit", "Seat rent", "Mess fee", "Registration"]
        rng.shuffle(rows)
        values = [[f"{rng.randint(1000, 50000):,}" for _ in cols] for _ in rows]
        target = rows.index("Seat rent")
        values[target] = [values[target][0]] * count
        relation = ("same", "dissent", "missing", "note")[index % 4]
        for kind in ("parent", "sibling"):
            uid = hashlib.sha256(f"{parent}/{kind}".encode()).hexdigest()[:20]
            matrix = [list(row) for row in values]
            note = False
            if kind == "sibling":
                if relation == "same":
                    matrix[(target + 1) % 4][0] = "61,234"
                if relation == "dissent":
                    matrix[target][-1] = "51,234"
                if relation == "missing":
                    matrix[target][1] = None
                if relation == "note":
                    note = True
            im = Image.new("RGB", (1400, 760), "white")
            draw = ImageDraw.Draw(im)
            draw.text(
                (60, 25),
                f"Fictional College {index + 1}   /   Development",
                font=heading,
                fill="black",
            )
            draw.text((60, 82), "UG hostel fees in INR per semester", font=body, fill="black")
            draw.text((60, 148), title, font=heading, fill="black")
            xs = [60] + [400 + 936 * j // count for j in range(count + 1)]
            for x in xs:
                draw.line((x, 216, x, 626), width=2, fill="black")
            for i in range(6):
                draw.line((60, 216 + 82 * i, 1336, 216 + 82 * i), width=2, fill="black")
            heads = list(cols)
            if note:
                heads[-1] += " *"
                draw.text(
                    (60, 665),
                    "* Last plan uses an annual amount for seat rent.",
                    font=body,
                    fill="black",
                )
            for i, row in enumerate([["Fee", *heads]] + [[r, *v] for r, v in zip(rows, matrix)]):
                for j, val in enumerate(row):
                    if val is not None:
                        draw.text(
                            ((xs[j] + xs[j + 1]) // 2, 257 + 82 * i),
                            val,
                            font=body,
                            fill="black",
                            anchor="mm",
                        )
            path = root / "pages" / f"{uid}.png"
            im.save(path)
            manifest.append(
                dict(
                    id=uid,
                    page_hash=hashlib.sha256(path.read_bytes()).hexdigest(),
                    parent_id=parent,
                    family_id=family,
                    kind=kind,
                    relation=relation,
                    mode="common",
                    row="Seat rent",
                    column=None,
                    table_title=title,
                )
            )
            table = dict(
                title=title,
                columns=heads,
                rows=[dict(label=r, values=v) for r, v in zip(rows, matrix)],
            )
            (root / "records" / f"{uid}.json").write_text(
                json.dumps(dict(tables=[table], target_table=0, footnote=note)), encoding="utf8"
            )
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=Path("private/common-pilot"))
    p.add_argument("--font", default="arial.ttf")
    args = p.parse_args()
    make_batch(args.output, args.font)
