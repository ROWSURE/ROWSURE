"""Build self-contained forms from the two shuffled packets, without generator labels."""

from pathlib import Path
import argparse
import base64
import hashlib
import json
from zipfile import ZipFile

TEMPLATE = Path(__file__).resolve().parents[1] / "study/reader.html"


def create(root, letter):
    if letter not in {"A", "B"}:
        raise ValueError("unknown reader")
    review = Path(root) / "review"
    pages = []
    with ZipFile(review / f"{letter}.zip") as z:
        tasks = json.loads(z.read("labels.json"))
        for item in tasks:
            if (
                set(item)
                != {
                    "id",
                    "page_hash",
                    "table",
                    "row",
                    "column",
                    "mode",
                    "answerable",
                    "value",
                    "sources",
                    "complete",
                }
                or any(item[k] is not None for k in ("answerable", "value", "complete"))
                or item["sources"] != []
            ):
                raise ValueError("only blank tasks permitted")
            raw = z.read(f"pages/{item['id']}.png")
            if hashlib.sha256(raw).hexdigest() != item["page_hash"]:
                raise ValueError("damaged page")
            pages.append("data:image/png;base64," + base64.b64encode(raw).decode())
    payload = json.dumps(dict(reader=letter, tasks=tasks, pages=pages), ensure_ascii=True).replace(
        "<", r"\u003c"
    )
    path = review / f"Reader-{letter}.html"
    path.write_text(
        TEMPLATE.read_text(encoding="utf8").replace("__BATCH__", payload), encoding="utf8"
    )
    return path


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path("private/pilot"))
    root = p.parse_args().root
    for letter in ("A", "B"):
        print(create(root, letter))
