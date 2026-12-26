"""Drawn notice checks with injected structured reads. No model inference."""

import json
from PIL import Image, ImageDraw, ImageFont

from .replay import ROOT, DEST, TESS, Layout, RealWitness, POLICY, run, digest, verify
from rowsure.fault_inject import make_clean_case


def check(path, title, caption):
    q, p, r, *_ = make_clean_case(0)
    sha = digest(path.read_bytes())
    p = p.model_copy(
        update=dict(image_path=str(path), page_hash=sha, source_sha256=sha, width=960, height=540)
    )
    q = q.model_copy(update=dict(page_hash=sha, table_title=title))
    r = r.model_copy(update=dict(page_hash=sha, title=caption))
    w = RealWitness(tessdata=TESS).extract(p)
    assert w.status == "read"
    s = run(q, p, {"B1": r}, w, "S", POLICY)
    layout = Layout(p, w, TESS)
    o, a, b = verify(q, layout, r)
    return dict(frozen_S=s.status, OCR2=o.status, A=a.status, B=b.status, reason=b.reason)


def main():
    DEST.mkdir(exist_ok=True, parents=True)
    source = ROOT / "release/post_freeze/notice_check"
    cases = json.loads((source / "results.json").read_bytes())["cases"]
    report = {}
    for name, c in zip(("caption", "year"), cases, strict=True):
        path = source / (name + ".png")
        assert digest(path.read_bytes()) == c["image_hash"]
        report[name] = check(path, c["request"], c["caption"])
    with Image.open(source / "year.png") as im:
        draw = ImageDraw.Draw(im)
        draw.text((490, 32), "2026-27", font=ImageFont.truetype("arial.ttf", 27), fill="black")
        path = DEST / "two-years.png"
        im.save(path)
    report["two_years"] = check(path, cases[1]["request"], cases[1]["caption"])
    report["positive_control"] = check(
        source / "caption.png", cases[0]["caption"], cases[0]["caption"]
    )
    print(report)
    for name, row in report.items():
        expected = "ACCEPT" if name == "positive_control" else "REVIEW"
        assert row["A"] == row["B"] == row["OCR2"] == expected
    (DEST / "notice_checks.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
