"""Adapted from eaa13c6 src/rowsure/table_html.py with strict structural validation.

Look up one request in the HTML table returned by BharatGen's own table prompt.

The model only transcribes. Table, row and column are matched exactly here, so a similar label
never matches. Anything irregular raises ValueError and becomes a parse fault.
"""

from html.parser import HTMLParser

from rowsure.adapters import amount, key


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.tables, self.table, self.cell = [], None, None
        self.outside, self.caption = [], None

    def handle_starttag(self, tag, attrs):
        if tag in (
            "script",
            "iframe",
            "object",
            "embed",
            "svg",
            "img",
            "form",
            "input",
            "link",
        ) or any(k.startswith("on") for k, _ in attrs):
            raise ValueError("active markup")
        if tag in ("table", "caption", "thead", "tbody", "tfoot", "tr", "td", "th"):
            parent = self.stack[-1] if self.stack else None
            allowed = {
                "table": (None,),
                "caption": ("table",),
                "tr": ("table", "thead", "tbody", "tfoot"),
                "td": ("tr",),
                "th": ("tr",),
            }
            if parent not in allowed.get(tag, ("table",)):
                raise ValueError("malformed nesting")
            self.stack.append(tag)
        if tag == "table":
            if self.table is not None:
                raise ValueError("nested table")
            self.table = dict(before=" ".join(self.outside), caption=None, rows=[])
            self.outside = []
        elif self.table is None:
            return
        elif tag == "caption":
            self.caption = []
        elif tag == "tr":
            self._close_cell()
            self.table["rows"].append([])
        elif tag in ("td", "th"):
            self._close_cell()
            if not self.table["rows"]:
                raise ValueError("cell outside a row")
            spans = {k: v for k, v in attrs if k in ("rowspan", "colspan")}
            down, across = (int(spans.get(k) or 1) for k in ("rowspan", "colspan"))
            if not (1 <= down <= 64 and 1 <= across <= 17):
                raise ValueError("invalid span")
            self.cell = ([], down, across)
        elif tag == "br" and self.cell:
            self.cell[0].append(" ")

    def handle_endtag(self, tag):
        if tag in ("table", "caption", "thead", "tbody", "tfoot", "tr", "td", "th") and (
            not self.stack or self.stack.pop() != tag
        ):
            raise ValueError("unbalanced tags")
        if tag in ("td", "th", "tr", "table"):
            self._close_cell()
        if tag == "caption" and self.caption is not None:
            self.table["caption"], self.caption = " ".join("".join(self.caption).split()), None
        if tag == "table" and self.table is not None:
            self.tables.append(self.table)
            self.table = None

    def handle_data(self, data):
        if self.caption is not None:
            self.caption.append(data)
        elif self.cell:
            self.cell[0].append(data)
        elif self.table is None and data.strip():
            self.outside.append(" ".join(data.split()))
        elif data.strip():
            raise ValueError("text outside a cell")

    def _close_cell(self):
        if self.cell:
            parts, down, across = self.cell
            self.table["rows"][-1].append((" ".join("".join(parts).split()), down, across))
            self.cell = None


def _grid(rows):
    """Expand merged cells. Every row must have the same width."""
    filled = {}
    for i, row in enumerate(rows):
        j = 0
        for text, down, across in row:
            while (i, j) in filled:
                j += 1
            for y in range(i, i + down):
                for x in range(j, j + across):
                    if (y, x) in filled:
                        raise ValueError("overlapping cells")
                    filled[y, x] = text
            j += across
    if not filled or max(y for y, _ in filled) >= len(rows):
        raise ValueError("empty table or span past the last row")
    width = max(x for _, x in filled) + 1
    if len(filled) != width * len(rows):
        raise ValueError("uneven rows")
    return [[filled[i, j] for j in range(width)] for i in range(len(rows))]


def _parse(raw):
    text = raw.strip()
    fenced = text.startswith("```") and text.endswith("```")
    if text.startswith("```") != text.endswith("```"):
        raise ValueError("truncated fence")
    if fenced:
        first, _, rest = text.partition("\n")
        if first not in ("```", "```html"):
            raise ValueError("unexpected code fence")
        text = rest[:-3]
    parser = _Tables()
    parser.feed(text)
    parser.close()
    if parser.stack or parser.table is not None or not parser.tables:
        raise ValueError("missing or unfinished table")
    out = []
    for t in parser.tables:
        rows = _grid(t["rows"])
        title = t["caption"] or t["before"] or None
        if len(rows[0]) > 1 and len(set(rows[0])) == 1 and rows[0][0]:
            title, rows = title or rows[0][0], rows[1:]  # A title printed as a full-width row.
        out.append((title, rows))
    return out, fenced


def lookup(raw, request):
    """Return (fields for Read, fence_stripped).

    HTML carries no programme, basis or currency, so those come from the request. The OCR checks
    still have to find them on the page before any verified arm can release an amount.
    """
    if request.mode not in ("specific", "common") or not request.row:
        raise ValueError("HTML lookup supports specific and common requests")
    tables, fenced = _parse(raw)
    wanted = key(request.table_title)
    named = [t for t in tables if t[0] and wanted and key(t[0]) == wanted]
    if not named and len(tables) == 1 and not tables[0][0]:
        named = tables  # One untitled table: the model was asked for this table only.
    base = dict(
        title=request.table_title,
        row=request.row,
        column=request.column,
        basis=request.basis,
        currency=request.currency,
        cells=[],
        primary=None,
    )
    if len(named) != 1:
        return dict(base, status="ambiguous"), fenced
    rows = named[0][1]
    first = next(
        (
            i
            for i, r in enumerate(rows)
            if any(amount(request.adapter, v) is not None for v in r[1:])
        ),
        None,
    )
    if not first or len(rows[0]) < 2 or len(rows[0]) > 17:
        raise ValueError("no heading row or no amounts")
    paths = []
    for j in range(1, len(rows[0])):
        path = []
        for r in rows[:first]:
            if r[j] and (not path or path[-1] != r[j]):
                path.append(r[j])
        if not path or not rows[first - 1][j]:
            raise ValueError("blank heading")
        paths.append(path)
    matches = [r for r in rows[first:] if key(r[0]) == key(request.row)]
    if not matches:
        return dict(base, status="absent"), fenced
    if len(matches) > 1:
        return dict(base, status="ambiguous"), fenced
    values = [v or None for v in matches[0][1:]]
    base["cells"] = [
        dict(column=p[-1], raw=v, note=None, header_path=p) for p, v in zip(paths, values)
    ]
    if request.mode == "common":
        amounts = [amount(request.adapter, v) for v in values]
        if len(amounts) < 2 or None in amounts:
            return dict(base, status="unclear"), fenced
        if len(set(amounts)) > 1:
            return dict(base, status="conflict"), fenced
        return dict(base, status="ok", primary=values[0]), fenced
    hits = [v for p, v in zip(paths, values) if key(p[-1]) == key(request.column)]
    if len(hits) != 1 or hits[0] is None:
        return dict(base, status="ambiguous" if len(hits) > 1 else "unclear"), fenced
    return dict(base, status="ok", primary=hits[0]), fenced
