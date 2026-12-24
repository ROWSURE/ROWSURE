"""Fresh fictional pages for comparing prompts. Development only, never calibration or blind data.

Each page carries three requests, like calibration. The words and boxes drawn here are saved for
local layout tests. They are not OCR output.
"""

import hashlib
import json
from pathlib import Path
from random import Random

from PIL import Image, ImageDraw, ImageFont

RUN_ID = "prompt-dev-1"
SEED = 9127
LAYOUTS = ("plain", "two_tables", "wide", "merged")
RELATIONS = ("equal", "equal", "missing", "missing", "unequal", "blank")
NEAR = ("Room rent", "Room rent advance")
OTHERS = ("Mess charges", "Electricity", "Establishment", "Medical fee", "Laundry", "Internet")
FONTS = ("arial.ttf", "times.ttf", "calibri.ttf")
WIDTH = 1600


def _digest(text, n=20):
    return hashlib.sha256(text.encode()).hexdigest()[:n]


def _amount(n):
    text = str(n)
    return text if n < 1000 else f"{n:,}" if n < 100000 else f"{text[:-5]},{text[-5:-3]},{text[-3:]}"


def make_record(layout, index, seed=SEED):
    rng = Random(f"{seed}/{layout}/{index}")
    count = dict(plain=3 + index % 2, two_tables=3, wide=6 + index % 3, merged=4)[layout]
    kind = dict(plain="Category", two_tables="Plan", wide="Group", merged="Category")[layout]
    columns = [f"{kind} {chr(65 + j) if kind != 'Group' else j + 1}" for j in range(count)]
    digits = (100000, 199999) if index % 3 == 2 and layout != "wide" else (10000, 98999)
    relation = RELATIONS[index]
    used = set()

    def fresh():
        while True:
            n = rng.randrange(*digits)
            if n not in used:
                used.add(n)
                return _amount(n)

    tables = []
    for programme in (("PG", "UG") if layout == "two_tables" else ("UG",)):
        labels = [*NEAR, *rng.sample(OTHERS, 4)]
        rng.shuffle(labels)
        rows = {label: [fresh() for _ in columns] for label in labels}
        if programme == "UG":
            plain = [x for x in labels if x not in NEAR]
            if relation == "missing":
                del rows["Room rent"]
            if relation == "equal":
                rows[plain[0]] = [fresh()] * count
            if relation == "blank":
                rows[plain[0]][count // 2] = None
        tables.append(dict(title=f"{programme} hostel fee schedule", columns=columns,
                           rows=[dict(label=k, values=v) for k, v in rows.items()]))

    def specific(row, column):
        value = next(r["values"] for r in tables[-1]["rows"] if r["label"] == row)[column]
        return dict(mode="specific", row=row, column=columns[column], value=value)

    near = "Room rent advance" if relation == "missing" else rng.choice(NEAR)
    first = rng.randrange(count)
    second = rng.choice([j for j in range(count) if j != first])
    requests = [specific(near, first), specific(plain[1], second)]
    if relation == "missing":
        requests.append(dict(mode="specific", row="Room rent", column=columns[first], value=None))
    elif relation == "blank":
        requests.append(specific(plain[0], count // 2))
    else:
        row = plain[0] if relation == "equal" else plain[2]
        values = next(r["values"] for r in tables[-1]["rows"] if r["label"] == row)
        requests.append(dict(mode="common", row=row, column=None,
                             value=values[0] if relation == "equal" else None))
    return dict(layout=layout, index=index, relation=relation, tables=tables, target=len(tables) - 1,
                institution=f"Fictional College {_digest(f'{seed}/{layout}/{index}', 4).upper()}",
                font=FONTS[index % 3], size=20 if layout == "wide" else (24, 30)[index % 2],
                requests=requests)


def draw(record):
    """Return the page image and the exact word boxes drawn on it."""
    size = record["size"]
    body = ImageFont.truetype(record["font"], size)
    head = ImageFont.truetype(record["font"], size + 6)
    line = int(size * 2.4)
    im = Image.new("RGB", (WIDTH, 2200), "white")
    pen = ImageDraw.Draw(im)
    words = []

    def put(x, y, text, font, centre=False):
        if centre:
            x -= pen.textlength(text, font=font) / 2
        for word in text.split(" "):
            pen.text((x, y), word, font=font, fill=(25, 25, 25), anchor="lm")
            words.append((word, pen.textbbox((x, y), word, font=font, anchor="lm")))
            x += pen.textlength(word + " ", font=font)

    y = 60
    put(WIDTH / 2, y, record["institution"], head, True)
    y += line
    put(WIDTH / 2, y, "UG and PG charges 2026-27. All amounts in INR per semester.", body, True)
    y += line
    for table in record["tables"]:
        y += line // 2
        put(WIDTH / 2, y, table["title"], head, True)
        y += line // 2 + 6
        left, first, right = 70, 400, WIDTH - 70
        n = len(table["columns"])
        xs = [left] + [first + (right - first) * j // n for j in range(n + 1)]
        merged = record["layout"] == "merged"
        rows = [["Particulars", *table["columns"]]]
        rows += [[r["label"], *r["values"]] for r in table["rows"]]
        top = y
        header = 2 if merged else 1
        bottom = top + line * (len(rows) + header - 1)
        pen.rectangle((left, top, right, top + line * header), fill=(236, 238, 240))
        for i in range(len(rows) + header):
            start = xs[1] if merged and i == 1 else left
            pen.line((start, top + line * i, right, top + line * i), fill="black", width=2)
        for j, x in enumerate(xs):
            inner = merged and 0 < j < len(xs) - 1 and j not in (1, 1 + n // 2)
            pen.line((x, top + (line if inner else 0), x, bottom), fill="black", width=2)
        if merged:
            for g, name in enumerate(("Existing residents", "New residents")):
                put((xs[1 + g * n // 2] + xs[1 + (g + 1) * n // 2]) / 2, top + line / 2, name, body, True)
        for i, row in enumerate(rows):
            for j, text in enumerate(row):
                cy = top + line * (i + header - 0.5)
                if merged and i == 0 and j == 0:
                    cy = top + line
                if text and j == 0:
                    put(xs[0] + 14, cy, text, body)
                elif text:
                    put((xs[j] + xs[j + 1]) / 2, cy, text, body, True)
        y = bottom + line // 2
    return im.crop((0, 0, WIDTH, int(y + line))), words


def make_batch(root, seed=SEED):
    """Write a label-free worker folder and a separate private key."""
    worker, private = Path(root) / "worker", Path(root) / "key"
    (worker / "pages").mkdir(parents=True, exist_ok=False)
    private.mkdir()
    tasks, key, page_words = [], [], {}
    for layout in LAYOUTS:
        for index in range(len(RELATIONS)):
            record = make_record(layout, index, seed)
            page_id = _digest(f"{seed}/{layout}/{index}/page")
            image, words = draw(record)
            path = worker / "pages" / f"{page_id}.png"
            image.save(path)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            meta = dict(run_id=RUN_ID, page_hash=sha, arm="F")
            page = dict(**meta, page_id=page_id, source_sha256=sha, page_index=0,
                        image_path=f"pages/{page_id}.png", width=image.width, height=image.height,
                        dpi=200, transform=[1.0, 0.0, 0.0, 1.0, 0.0, 0.0])
            page_words[page_id] = words
            table = record["tables"][record["target"]]
            for n, r in enumerate(record["requests"]):
                request_id = _digest(f"{page_id}/{n}")
                tasks.append(dict(page=page, request=dict(
                    **meta, request_id=request_id, page_id=page_id, adapter="campus_fee",
                    mode=r["mode"], programme="UG", row=r["row"], column=r["column"],
                    basis="semester", currency="INR", table_title=table["title"], is_table_crop=False)))
                rows = [x["label"] for x in table["rows"]]
                present = r["row"] in rows
                spot = f"{page_id}/t{record['target'] + 1}/r{rows.index(r['row']) + 1}" if present else None
                answerable = r["value"] is not None
                cells = ([] if not answerable else [f"{spot}/c{table['columns'].index(r['column']) + 1}"]
                         if r["column"] else [f"{spot}/c{j + 1}" for j in range(len(table["columns"]))])
                key.append(dict(
                    layout=layout, relation=record["relation"], case=n, complete=True,
                    columns=table["columns"],
                    row_values=table["rows"][rows.index(r["row"])]["values"] if present else None,
                    gold=dict(**meta, request_id=request_id, truth_source="generator_plus_key",
                              readable=True, family_id=layout, parent_id=page_id, source_cell=cells,
                              value=r["value"], answerable=answerable)))
    Random(seed).shuffle(tasks)
    for path, value in ((worker / "tasks.json", tasks), (private / "key.json", key),
                        (private / "words.json", page_words)):
        path.write_text(json.dumps(value, indent=1), encoding="utf-8")
    return tasks, key
