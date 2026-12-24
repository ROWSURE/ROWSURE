"""Answer-blind layout extraction. Only pixels and OCR words enter this module."""

import hashlib
from pathlib import Path
import re
import cv2
import numpy as np
from rowsure.contracts import Box, WitnessTable, WitnessCell, Fault
from rowsure.adapters import key


def runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[0, mask, 0].astype(np.int8)))
    return [(int(a) + int(b) - 1) // 2 for a, b in edges.reshape(-1, 2)]


def box(x0, y0, x1, y1):
    return Box(x0=float(x0), y0=float(y0), x1=float(x1), y1=float(y1))


def inside(word, b):
    a = word.bbox
    return 2 * b.x0 <= a.x0 + a.x1 < 2 * b.x1 and 2 * b.y0 <= a.y0 + a.y1 < 2 * b.y1


def text(words):
    return " ".join(w.raw_text for w in sorted(words, key=lambda w: w.bbox.x0)).strip()


def overlap(a, b):
    return min(a.x1, b.x1) > max(a.x0, b.x0) and min(a.y1, b.y1) > max(a.y0, b.y0)


def lines(words):
    out = []
    for w in sorted(words, key=lambda w: w.bbox.y0):
        if not out or w.bbox.y0 >= max(v.bbox.y1 for v in out[-1]):
            out.append([])
        out[-1].append(w)
    return out


def gutters(words):
    # Repeated bands of white space across every line. Never count numeric matches.
    rows = lines(words)
    if len(rows) < 3:
        return
    height = np.median([w.bbox.y1 - w.bbox.y0 for w in words])
    if height <= 0:
        return
    width = int(max(w.bbox.x1 for w in words)) + 2
    cover = np.zeros(width, dtype=bool)
    for w in words:
        cover[int(w.bbox.x0) : int(w.bbox.x1) + 1] = True
    ends = np.flatnonzero(np.diff(np.r_[0, cover, 0].astype(np.int8)))
    xs = (
        [int(ends[0])]
        + [int((a + b) // 2) for a, b in zip(ends[1::2], ends[2::2]) if b - a > 1.5 * height]
        + [width - 1]
    )
    if len(xs) < 3:
        return
    ys = [int(min(w.bbox.y0 for w in rows[0]))]
    ys += [
        int((max(w.bbox.y1 for w in a) + min(w.bbox.y0 for w in b)) / 2)
        for a, b in zip(rows, rows[1:])
    ]
    ys.append(int(max(w.bbox.y1 for w in words)) + 1)
    return xs, ys


def detect(gray, words):
    words = [w for w in words if w.raw_text.strip()]
    h, w = gray.shape
    mask = (gray < 160).astype("uint8")
    horizontal = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1, max(10, w // 30)), np.uint8))
    vertical = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((max(10, h // 30), 1), np.uint8))
    contours, _ = cv2.findContours(
        horizontal | vertical, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    frames = sorted([cv2.boundingRect(c) for c in contours], key=lambda r: (r[1], r[0]))
    tables = []
    cells = []
    previous = 0
    global_flags = set()
    grids = []
    for x, y, bw, bh in frames:
        if bw < 0.15 * w or bh < 20:
            continue
        xs = [x + i for i in runs(vertical[y : y + bh, x : x + bw].mean(0) > 0.4)]
        ys = [y + i for i in runs(horizontal[y : y + bh, x : x + bw].mean(1) > 0.45)]
        if len(xs) >= 3 and len(ys) >= 3:
            grids.append((xs, ys, True))
        elif len(xs) > 0:
            global_flags.add("OPEN_SIDE")
    if not grids:
        gaps = gutters(words)
        if gaps:
            grids = [(*gaps, False)]
    if len(grids) > 16:
        raise ValueError("excess tables")
    if any(a.bbox.x1 > w or a.bbox.y1 > h for a in words):
        global_flags.add("EDGE")
    if re.search(r"\b(continued|contd|cont['’]?d|footnote)\b|[*†‡]", text(words), re.I):
        global_flags.add("OPEN_SIDE")
    for xs, ys, ruled in grids:
        flags = set()
        if len(xs) > 18 or len(ys) > 256:
            raise ValueError("excess grid")
        if min(xs[0], ys[0], w - xs[-1], h - ys[-1]) <= 3:
            flags.add("EDGE")
        # Ink aligned with the grid, outside its left/right border, can be an unassigned column.
        for strip in (
            mask[ys[0] : ys[-1], : max(0, xs[0] - 3)],
            mask[ys[0] : ys[-1], xs[-1] + 4 :],
        ):
            if strip.size and strip.sum() >= 12:
                flags.add("INK_OUTSIDE")
        b = box(xs[0], ys[0], xs[-1], ys[-1])
        if any(overlap(t.bbox, b) for t in tables):
            flags.add("PATH_NOT_UNIQUE")
        tid = f"t{len(tables) + 1}"
        above = lines([v for v in words if previous <= v.bbox.y0 and v.bbox.y1 <= ys[0]])
        title = text(above[-1]) if above else None
        previous = ys[-1]
        local = [v for v in words if inside(v, b)]
        if any(overlap(a.bbox, z.bbox) for i, a in enumerate(local) for z in local[:i]):
            flags.add("PATH_NOT_UNIQUE")
        if min(np.diff(xs)) < 8 or min(np.diff(ys)) < 8:
            raise ValueError("small cells")
        if ruled:
            for y in ys:
                if horizontal[y, xs[0] : xs[-1]].mean() < 0.96:
                    flags.add("RULE_MISSING_IN_ROW")
            for x in xs:
                if vertical[ys[0] : ys[-1], x].mean() < 0.96:
                    flags.add("RULE_MISSING_IN_ROW")
        matrix = []
        for top, bottom in zip(ys, ys[1:]):
            row = []
            for j, (left, right) in enumerate(zip(xs, xs[1:])):
                rect = box(left, top, right, bottom)
                group = [v for v in local if inside(v, rect)]
                if any(
                    v.bbox.x0 < left or v.bbox.x1 > right or v.bbox.y0 < top or v.bbox.y1 > bottom
                    for v in group
                ):
                    flags.add("PATH_NOT_UNIQUE")
                raw = text(group)
                ink = mask[top + 2 : bottom - 1, left + 2 : right - 1].copy()
                if not raw and ink.sum() >= 5:
                    flags.add("INK_OUTSIDE")
                if not ruled and not raw:
                    flags.add("COUNT_MISMATCH")
                if len(matrix) and j:
                    if sum(bool(re.search(r"\d", v.raw_text)) for v in group) > 1:
                        flags.add("TWO_TOKENS")
                    for v in group:
                        r = v.bbox
                        ink[
                            max(0, int(r.y0) - top - 4) : int(r.y1) - top + 1,
                            max(0, int(r.x0) - left - 4) : int(r.x1) - left + 1,
                        ] = 0
                    if ink.sum() > 12:
                        flags.add("INK_OUTSIDE")
                row.append((rect, raw or None))
            matrix.append(row)
        headers = [v for _, v in matrix[0][1:]]
        labels = [r[0][1] for r in matrix[1:]]
        for seq in (headers, labels):
            if not all(seq) or len({key(v) for v in seq}) != len(seq):
                flags.add("LABEL_REPEATED")
        for i, row in enumerate(matrix[1:], 1):
            for j, (rect, value) in enumerate(row[1:], 1):
                col = headers[j - 1]
                cells.append(
                    WitnessCell(
                        table_id=tid,
                        row=row[0][1],
                        col=col,
                        bbox=rect,
                        raw=value,
                        header_path=[col] if col else [],
                        section=title,
                    )
                )
        n = len(headers)
        gaps = gutters(local)
        ng = len(gaps[0]) - 2 if gaps else None
        if ng is not None and ng != n:
            flags.add("COUNT_MISMATCH")
        tables.append(
            WitnessTable(
                table_id=tid,
                bbox=b,
                title_text=title,
                rules_x=list(map(float, xs)) if ruled else None,
                n_cols_rules=n if ruled else None,
                n_cols_gutters=ng,
                flags=sorted(flags),
            )
        )
    if len({key(t.title_text) for t in tables}) < len(tables):
        global_flags.add("LABEL_REPEATED")
    for word in words:
        if not any(inside(word, t.bbox) for t in tables) and re.search(r"\d", word.raw_text):
            # A dated caption above the grid is allowed. Adjacent amounts are not.
            if any(t.bbox.y0 <= word.bbox.y0 < t.bbox.y1 for t in tables) or (
                tables and word.bbox.y0 >= tables[-1].bbox.y1
            ):
                global_flags.add("INK_OUTSIDE")
    for t in tables:
        t.flags = sorted(set(t.flags) | global_flags)
    return tables, cells


def locate(page, witness):
    try:
        data = Path(page.image_path).read_bytes()
        if (
            page.page_hash != witness.page_hash
            or hashlib.sha256(data).hexdigest() != page.page_hash
        ):
            raise ValueError("provenance")
        gray = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        if gray.shape != (page.height, page.width):
            raise ValueError("dimensions")
        tables, cells = detect(gray, witness.words)
        return witness.model_copy(update=dict(tables=tables, cells=cells))
    except Exception as exc:
        return witness.model_copy(
            update=dict(
                status="unreadable",
                tables=[],
                cells=[],
                fault=Fault(code="LAYOUT", detail=type(exc).__name__),
            )
        )


def extract(page, lang="en", *, tessdata="private/tessdata"):
    from rowsure.witness import extract as ocr

    return locate(page, ocr(page, lang, tessdata=tessdata))


class RealWitness:
    """Pipeline-compatible witness adapter running OCR and layout location."""

    def __init__(self, tessdata="private/tessdata"):
        self.tessdata = tessdata

    def extract(self, page, lang="en"):
        return extract(page, lang, tessdata=self.tessdata)


def extract_boxes(witness):
    """Return detected table and cell bounding boxes from a Witness record."""
    return {
        "tables": [
            {
                "table_id": t.table_id,
                "bbox": t.bbox.model_dump(),
                "title_text": t.title_text,
                "flags": list(t.flags),
            }
            for t in witness.tables
        ],
        "cells": [
            {
                "table_id": c.table_id,
                "row": c.row,
                "col": c.col,
                "bbox": c.bbox.model_dump(),
                "raw": c.raw,
            }
            for c in witness.cells
        ],
    }
