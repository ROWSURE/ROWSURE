"""Answer-blind layout extraction. Only pixels and OCR words enter this module."""

import hashlib
from pathlib import Path
import re
import cv2
import numpy as np
from rowsure.contracts import Box, WitnessTable, WitnessCell, Fault
from rowsure.adapters import amount, key, label_key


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


def grid_lines(strength, threshold):
    """Treat strokes in a double border as one separator, keeping its strongest stroke."""
    groups = []
    for position in runs(strength > threshold):
        if not groups or position - groups[-1][0] >= 8:
            groups.append([])
        groups[-1].append(position)
    return [max(group, key=lambda p: strength[p]) for group in groups]


def header_depth(matrix, vertical, xs, ys, ruled):
    depth = 1
    if not ruled:
        return depth
    while depth < min(3, len(matrix) - 1):
        band = vertical[ys[depth - 1] : ys[depth], :]
        merged = any(band[:, max(0, x - 2) : x + 3].max(axis=1).mean() < .55 for x in xs[2:-1])
        if not merged or any(amount('campus_fee', value) is not None
                             for band_cells in matrix[depth - 1:depth + 1] for _, value, _ in band_cells[1:]):
            break
        depth += 1
    return depth


def header_parts(matrix, depth, index, words, vertical, xs, ys, ruled):
    parts = []
    for i in range(depth):
        if ruled and i < depth - 1:
            band = vertical[ys[i] : ys[i + 1], :]
            boundaries = [j for j, x in enumerate(xs) if j in (0, len(xs) - 1)
                          or band[:, max(0, x - 2) : x + 3].max(axis=1).mean() >= .55]
            left = max(j for j in boundaries if j <= index)
            right = min(j for j in boundaries if j > index)
            region = box(xs[left], ys[i], xs[right], ys[i + 1])
            part = text([word for word in words if inside(word, region)])
        else:
            part = matrix[i][index][1]
        if part and (not parts or part != parts[-1]):
            parts.append(part)
    return parts


def ordinal_header(row):
    if label_key(row[0][1]) or len(row) < 4:
        return False
    tokens = [re.sub(r'\s+', '', value or '') for _, value, _ in row[1:]]
    # An empty stub followed by the column numbers, with an optional formula
    # such as 1-2=3 for the last column, is part of the header.
    return all(token == str(i) or (i == len(tokens) and
               re.fullmatch(r'[1-9]\d*(?:[+−-][1-9]\d*)+=' + str(i), token))
               for i, token in enumerate(tokens, 1))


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
        xs = [x + i for i in grid_lines(vertical[y : y + bh, x : x + bw].mean(0), .4)]
        ys = [y + i for i in grid_lines(horizontal[y : y + bh, x : x + bw].mean(1), .45)]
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
    nonrule_ink = mask & (1 - (horizontal | vertical))
    for xs, ys, ruled in grids:
        flags = set()
        if len(xs) > 18 or len(ys) > 256:
            raise ValueError("excess grid")
        if min(xs[0], ys[0], w - xs[-1], h - ys[-1]) <= 3:
            flags.add("EDGE")
        b = box(xs[0], ys[0], xs[-1], ys[-1])
        if any(overlap(t.bbox, b) for t in tables):
            flags.add("PATH_NOT_UNIQUE")
        tid = f"t{len(tables) + 1}"
        above = lines([v for v in words if previous <= v.bbox.y0 and v.bbox.y1 <= ys[0]])
        title = text(above[-1]) if above else None
        previous = ys[-1]
        local = [v for v in words if inside(v, b)]
        if re.search(r"\b(continued|contd|cont['’]?d)\b", title or '', re.I):
            flags.add("OPEN_SIDE")
        if min(np.diff(xs)) < 8 or min(np.diff(ys)) < 8:
            continue
        matrix = []
        for top, bottom in zip(ys, ys[1:]):
            row = []
            lateral_ink = (nonrule_ink[top:bottom, :max(0, xs[0] - 5)].sum()
                           + nonrule_ink[top:bottom, xs[-1] + 5:].sum())
            lateral_amount = any(
                top * 2 <= word.bbox.y0 + word.bbox.y1 < bottom * 2
                and (word.bbox.x1 < xs[0] or word.bbox.x0 > xs[-1])
                and re.search(r'\d', word.raw_text) for word in words
            )
            for left, right in zip(xs, xs[1:]):
                local_flags = set()
                rect = box(left, top, right, bottom)
                group = [v for v in local if inside(v, rect)]
                if any(
                    v.bbox.x0 < left or v.bbox.x1 > right or v.bbox.y0 < top or v.bbox.y1 > bottom
                    for v in group
                ):
                    local_flags.add("PATH_NOT_UNIQUE")
                if any(overlap(a.bbox, z.bbox) for i, a in enumerate(group) for z in group[:i]):
                    local_flags.add("PATH_NOT_UNIQUE")
                raw = ' '.join(text(line) for line in lines(group))
                ink = nonrule_ink[top + 2 : bottom - 1, left + 2 : right - 1].copy()
                if lateral_amount or lateral_ink >= 12 or (not raw and ink.sum() >= 5):
                    local_flags.add("INK_OUTSIDE")
                if not ruled and not raw:
                    local_flags.add("COUNT_MISMATCH")
                if ruled:
                    sides = [vertical[top:bottom, max(0, x - 2):x + 3].max(axis=1).mean() for x in (left, right)]
                    ends = [horizontal[max(0, y - 2):y + 3, left:right].max(axis=0).mean() for y in (top, bottom)]
                    if min(sides + ends) < .96:
                        local_flags.add("RULE_MISSING_IN_ROW")
                for word in group:
                    r = word.bbox
                    ink[max(0, int(r.y0) - top - 4):int(r.y1) - top + 3,
                        max(0, int(r.x0) - left - 4):int(r.x1) - left + 3] = 0
                if ink.sum() > 12:
                    local_flags.add("INK_OUTSIDE")
                if sum(bool(re.search(r"\d", v.raw_text)) for v in group) > 1 and amount('campus_fee', raw) is None:
                    local_flags.add("TWO_TOKENS")
                row.append((rect, raw or None, local_flags))
            matrix.append(row)
        depth = header_depth(matrix, vertical, xs, ys, ruled)
        if ruled:
            leaf = vertical[ys[depth - 1]:ys[depth], :]
            if any(leaf[:, max(0, x - 2):x + 3].max(axis=1).mean() < .55 for x in xs[2:-1]):
                flags.add('RULE_MISSING_IN_ROW')
        paths = [header_parts(matrix, depth, j, local, vertical, xs, ys, ruled) for j in range(len(xs) - 1)]
        label_index = 1 if len(paths) >= 3 and label_key(paths[0][-1] if paths[0] else None) in (
            's no', 'sr no', 'sl no', 'sn', 'serial no'
        ) else 0
        paths = paths[label_index + 1:]
        headers = [path[-1] if path else None for path in paths]
        body = depth + int(depth < len(matrix) and ordinal_header(matrix[depth]))
        labels = [r[label_index][1] for r in matrix[body:]]
        for seq in (headers, labels):
            if not all(seq) or len({key(v) for v in seq}) != len(seq):
                flags.add("LABEL_REPEATED")
        for row in matrix[body:]:
            for j, (rect, value, local_flags) in enumerate(row[label_index + 1:]):
                col = headers[j]
                cells.append(
                    WitnessCell(
                        table_id=tid,
                        row=row[label_index][1],
                        col=col,
                        bbox=rect,
                        raw=value,
                        header_path=paths[j],
                        section=title,
                        flags=sorted(local_flags | (row[label_index][2] & {'PATH_NOT_UNIQUE'})),
                    )
                )
        n = len(headers)
        gaps = gutters(local)
        ng = len(gaps[0]) - 2 - label_index if gaps else None
        if ng is not None and ng != n:
            flags.add("COUNT_MISMATCH")
        tables.append(
            WitnessTable(
                table_id=tid,
                bbox=b,
                title_text=title,
                rules_x=list(map(float, xs[label_index:])) if ruled else None,
                n_cols_rules=n if ruled else None,
                n_cols_gutters=ng,
                flags=sorted(flags),
            )
        )
    if len({key(t.title_text) for t in tables}) < len(tables):
        global_flags.add("LABEL_REPEATED")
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
