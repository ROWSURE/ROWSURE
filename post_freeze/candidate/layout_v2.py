"""Page-only evidence. No proposal or gold participates in geometry or OCR."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re

import cv2
import numpy as np
from PIL import Image
import tesserocr

from rowsure.locate import box, detect, grid_lines, inside, lines, text
from rowsure.runner import digest


def project(rect, matrix, width, height):
    a, b, c, d = rect
    pts = np.array([[a, b, 1], [c, b, 1], [c, d, 1], [a, d, 1]]) @ matrix.T
    return tuple(
        map(
            int,
            np.r_[
                np.maximum(0, np.floor(pts.min(0))),
                np.minimum([width, height], np.ceil(pts.max(0))),
            ],
        )
    )


def straighten(gray):
    h, w = gray.shape
    found = cv2.HoughLinesP(
        cv2.Canny(gray, 60, 160), 1, np.pi / 1800, 90, minLineLength=w // 4, maxLineGap=7
    )
    angles = (
        []
        if found is None
        else [
            np.degrees(np.arctan2(y2 - y, x2 - x))
            for x, y, x2, y2 in found[:, 0]
            if x2 - x > w // 5 and abs(y2 - y) < 0.1 * (x2 - x)
        ]
    )
    angle = float(np.median(angles)) if len(angles) >= 3 else 0.0
    if abs(angle) < 0.14:
        angle = 0.0
    mat = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
    return cv2.warpAffine(gray, mat, (w, h), borderValue=255), mat, angle


def rect(b):
    return tuple(map(int, (b.x0, b.y0, b.x1, b.y1)))


def words_in(words, region):
    if region[1] >= region[3] or region[0] >= region[2]:
        return []
    b = box(*region)
    return [v for v in words if inside(v, b)]


def phrase(words):
    return " ".join(text(line) for line in lines(words))


@lru_cache(maxsize=2)
def engine(folder):
    return tesserocr.PyTessBaseAPI(path=folder, lang="eng", psm=tesserocr.PSM.SINGLE_BLOCK)


@dataclass
class Cell:
    address: str
    row: str
    path: list
    printed: str
    bounds: tuple
    row_box: tuple
    spans: list
    geometry: bool
    scope: str
    title: str
    shifted: bool


def spaces(words):
    """Group words on each baseline using gaps only. Retain x tracks across rows."""
    groups = []
    for line in lines([w for w in words if w.raw_text.strip("| ")]):
        height = np.median([w.bbox.y1 - w.bbox.y0 for w in line])
        last = None
        for w in sorted(line, key=lambda w: w.bbox.x0):
            x, y, r, b = rect(w.bbox)
            if last is None or x - last[2] > max(5, 0.85 * height):
                last = [x, y, r, b]
                groups.append(last)
            else:
                last[1] = min(last[1], y)
                last[2] = max(last[2], r)
                last[3] = max(last[3], b)
    return groups


def gap_agrees(groups, region):
    x, y, r, b = region
    hits = [g for g in groups if x < (g[0] + g[2]) / 2 < r and y < (g[1] + g[3]) / 2 < b]
    if len(hits) != 1:
        return False
    word_left, t, u, v = hits[0]
    if word_left <= x or u >= r or t <= y or v >= b:
        return False
    # An independent left, centre or right alignment on another baseline.
    tol = max(4, min((r - x) * 0.15, v - t))
    return any(
        (d < y or z > b)
        and abs((c - a) - (u - word_left)) < max(u - word_left, 12)
        and min(abs(a - word_left), abs(c - u), abs((a + c - word_left - u) / 2)) < tol
        for a, z, c, d in groups
    )


class Layout:
    def __init__(self, page, witness, tessdata, data=None):
        data = data if data is not None else Path(page.image_path).read_bytes()
        if digest(data) != page.page_hash or witness.page_hash != page.page_hash:
            raise ValueError("Page digest mismatch")
        gray = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        if gray.shape != (page.height, page.width):
            raise ValueError("Page dimensions changed")
        self.gray, m, self.angle = straighten(gray)
        self.inverse = cv2.invertAffineTransform(m)
        self.page = page
        self.tessdata = str(Path(tessdata).resolve())
        self.cache = {}
        self.words = []
        for w in witness.words:
            x, y, r, b = project(rect(w.bbox), m, page.width, page.height)
            if r > x and b > y:
                self.words.append(w.model_copy(update={"bbox": box(x, y, r, b)}))
        self.cells = []
        self.heading = ""
        self.tables, self.raw = (
            detect(self.gray, self.words)
            if self.angle or not witness.tables
            else (witness.tables, witness.cells)
        )
        self.page_text = phrase(self.words)
        mask = (self.gray < 165).astype("uint8")
        self.v = cv2.morphologyEx(
            mask, cv2.MORPH_OPEN, np.ones((max(12, page.height // 55), 1), np.uint8)
        )
        self.h = cv2.morphologyEx(
            mask, cv2.MORPH_OPEN, np.ones((1, max(12, page.width // 40)), np.uint8)
        )
        self.ink = mask & ~(self.v | self.h)
        self.construct()

    def reread(self, region):
        if region not in self.cache:
            x, y, r, b = region
            patch = self.gray[y + 2 : b - 1, x + 2 : r - 1]
            if patch.size == 0:
                return ""
            crop = cv2.resize(patch, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            api = engine(self.tessdata)
            api.ClearAdaptiveClassifier()
            api.SetImage(
                Image.fromarray(
                    cv2.copyMakeBorder(crop, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
                )
            )
            self.cache[region] = " ".join(api.GetUTF8Text().split())
        return self.cache[region]

    def original(self, region):
        return project(region, self.inverse, self.page.width, self.page.height)

    def ruled(self, region):
        x, y, r, b = region
        if min(x, y) < 2 or r >= self.page.width - 2 or b >= self.page.height - 2:
            return False
        sides = [self.v[y:b, k - 2 : k + 3].max(1).mean() for k in (x, r)]
        ends = [self.h[k - 2 : k + 3, x:r].max(0).mean() for k in (y, b)]
        return min(sides + ends) > 0.93

    def span_agrees(self, region):
        """Check the ink run in the header against gaps on either side."""
        x, y, r, b = region
        if not self.ruled(region):
            return False
        projection = self.ink[y + 3 : b - 2].sum(0)
        ink = np.flatnonzero(projection[x + 2 : r - 1] > 1) + x + 2
        if not len(ink):
            return False
        center = (ink.min() + ink.max()) / 2
        return abs(center - (x + r) / 2) < 0.24 * (r - x) and all(
            np.count_nonzero(projection[k - 5 : k + 6] == 0) >= 3 for k in (x, r)
        )

    def construct(self):
        start = 0
        for table in self.tables:
            x, y, r, b = rect(table.bbox)
            cells = [c for c in self.raw if c.table_id == table.table_id]
            if not cells or not table.rules_x:
                continue
            xs = list(map(int, table.rules_x))
            top = int(min(c.bbox.y0 for c in cells))
            local = words_in(self.words, (x, y, r, b))
            groups = spaces(words_in(local, (x, top, r, b)))
            title = phrase(words_in(self.words, (0, start, self.page.width, y)))
            if not start:
                self.heading = re.split(r"\btable\s+\w+\b", title, flags=re.I)[0]
            start = max(start, b)
            ys = (
                [y]
                + [
                    y + k
                    for k in grid_lines(self.h[y:top, x:r].mean(1), 0.42)
                    if k > 6 and y + k < top - 6
                ]
                + [top]
            )
            headers = []
            for left, right in zip(xs[1:], xs[2:]):
                spans = []
                for a, d in zip(ys, ys[1:]):
                    edges = [k for k in xs if self.v[a:d, k - 2 : k + 3].max(1).mean() > 0.65]
                    low = max((k for k in edges if k <= left), default=x)
                    high = min((k for k in edges if k >= right), default=r)
                    region = (low, a, high, d)
                    spans.append((region, phrase(words_in(local, region))))
                headers.append(spans)
            scope = " ".join([title, phrase(words_in(local, (x, y, r, top)))])
            # A shared page heading may provide units, never a different table's title.
            if y > int(self.tables[0].bbox.y0) and not re.search(
                r"\b(?:boys|girls)\b", self.heading, re.I
            ):
                shared = re.findall(
                    r"\b(?:INR|Rs\.?|rupees?)\s+per\s+(?:semester|year)\b", self.heading, re.I
                )
                scope += " " + " ".join(shared)
            row_starts = sorted({c.bbox.y0 for c in cells})
            # A narrow serial stub followed by a wide text column is not a value column.
            stubs = {c.bbox.y0: c for c in cells if c.bbox.x0 == xs[1]}
            shifted = (
                len(xs) >= 4
                and xs[1] - xs[0] < 0.35 * (xs[2] - xs[1])
                and sum(bool(re.search(r"[A-Za-z]{3}", c.raw or "")) for c in stubs.values())
                > len(stubs) / 2
                and all(
                    len(re.findall(r"[a-z]", (c.row or "").lower())) < 3 for c in stubs.values()
                )
            )
            for c in cells:
                bounds = rect(c.bbox)
                left, a, right, d = bounds
                col = xs.index(left)
                row = row_starts.index(c.bbox.y0) + 1
                if shifted and col == 1:
                    continue
                stub = int(shifted)
                row_box = (xs[stub], a, xs[stub + 1], d)
                label = stubs[c.bbox.y0].raw if shifted else c.row
                printed = c.raw or ""
                nearby = words_in(local, bounds)
                # Unexplained ink, including a missed prefix, needs a local check.
                ok = (
                    self.ruled(bounds)
                    and gap_agrees(groups, bounds)
                    and not (set(c.flags) & {"PATH_NOT_UNIQUE", "TWO_TOKENS"})
                )
                if ok and nearby:
                    patch = self.ink[a + 3 : d - 2, left + 3 : right - 2].copy()
                    for w in nearby:
                        word_left, t, u, v = rect(w.bbox)
                        patch[
                            max(0, t - a - 6) : v - a + 1,
                            max(0, word_left - left - 6) : u - left + 1,
                        ] = 0
                    if patch.sum() > 12:
                        ok = False
                spans = headers[col - 1]
                address = f"{self.page.page_id}/{table.table_id}/r{row}/c{col - stub}"
                self.cells.append(
                    Cell(
                        address,
                        label or "",
                        c.header_path,
                        printed,
                        self.original(bounds),
                        row_box,
                        spans,
                        bool(ok),
                        scope,
                        title,
                        shifted,
                    )
                )
