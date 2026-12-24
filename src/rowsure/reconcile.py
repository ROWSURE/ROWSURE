"""Bind logical requests to physical addresses before looking at any proposed value."""

from rowsure.adapters import key, context, has, amount
from rowsure.contracts import Evidence, Slot, Fault
from rowsure.locate import overlap


def meta(q):
    return dict(run_id=q.run_id, page_hash=q.page_hash, request_id=q.request_id, arm=q.arm)


def matching(q, r):
    return (r.run_id, r.page_hash, getattr(r, "request_id", q.request_id)) == (
        q.run_id,
        q.page_hash,
        q.request_id,
    )


def select(q, w, row, title):
    tables = [t for t in w.tables if not title or key(t.title_text) == key(title)]
    if len(tables) != 1:
        raise ValueError("TABLE_NOT_UNIQUE")
    t = tables[0]
    all_cells = [c for c in w.cells if c.table_id == t.table_id]
    if not all_cells:
        raise ValueError("NO_CELLS")
    y_positions = sorted({c.bbox.y0 for c in all_cells})
    cells = sorted([c for c in all_cells if key(c.row) == key(row)], key=lambda c: c.bbox.x0)
    if not cells:
        return t, []
    if len(cells) > 16 or len({c.bbox.y0 for c in cells}) != 1:
        raise ValueError("ROW_NOT_UNIQUE")
    cols = [key(c.col) for c in cells]
    if not all(cols) or len(set(cols)) != len(cols):
        raise ValueError("DUPLICATE_HEADING")
    result = []
    for j, c in enumerate(cells):
        b = c.bbox
        if not (t.bbox.x0 <= b.x0 < b.x1 <= t.bbox.x1 and t.bbox.y0 <= b.y0 < b.y1 <= t.bbox.y1):
            raise ValueError("CELL_OUTSIDE")
        if any(overlap(b, v.bbox) for v in cells[:j]):
            raise ValueError("OVERLAP")
        idx = y_positions.index(b.y0) + 1
        result.append((f"{q.page_id}/{t.table_id}/r{idx}/c{j + 1}", c))
    return t, result


def build(q, page, reads, w, adapter):
    base = dict(
        **meta(q),
        mode=q.mode,
        adapter=q.adapter,
        slots=[],
        worlds=[],
        primary=None,
        primary_addresses=[],
        closure="OPEN",
        clear_scope=False,
        hard_conflict=False,
        dual_absence=False,
        is_table_crop=q.is_table_crop,
    )

    def stop(reason, **fields):
        return Evidence(**(base | dict(closure_reasons=[reason]) | fields))

    if (
        len(reads) != 1
        or adapter != q.adapter
        or not all(matching(q, r) for r in [*reads, w, page])
        or page.page_id != q.page_id
    ):
        return stop("PROVENANCE", fault=Fault(code="PROVENANCE"))
    r = reads[0]
    if r.fault or w.fault or r.hit_cap or w.status != "read":
        return stop("FAULT", fault=r.fault or w.fault or Fault(code="READ_FAILED"))
    if q.mode == "specific" and not key(q.column):
        return stop("NEED_COLUMN", need_column=True)
    if r.status not in ("ok", "absent") or q.is_table_crop:
        return stop("UNCLEAR")
    row = q.row or r.row
    column = q.column or (r.column if q.mode == "question" else None)
    if q.mode == "question":
        mentions = [c.column for c in r.cells if has(q.question, c.column)]
        if len(mentions) != 1 or column and key(column) != key(mentions[0]):
            return stop("UNBOUND_QUESTION")
        column = mentions[0]
    if not key(row) or (
        q.mode == "question" and (not has(q.question, row) or not has(q.question, column))
    ):
        return stop("UNBOUND_QUESTION")
    try:
        table, entries = select(q, w, row, q.table_title or r.title)
    except ValueError as exc:
        return stop(str(exc))
    ruled = table.n_cols_rules is not None
    base["closure_basis"] = "LINES_AND_GAPS" if ruled else "GAPS_ONLY"
    inventory = q.arm in ("I", "F")
    local = q.arm == "S"
    if not ruled and q.adapter == "campus_fee":
        return stop("NO_GRID")
    fatal = set(table.flags)
    if not inventory and r.status != "absent":
        fatal.discard("COUNT_MISMATCH")
    if fatal:
        return stop(sorted(fatal)[0])
    if any(
        other.flags
        for other in w.tables
        if other.table_id != table.table_id and key(other.title_text) == key(table.title_text)
    ):
        return stop("DUPLICATE_SECTION")
    if any(c.bbox.x1 > page.width or c.bbox.y1 > page.height for c in w.cells):
        return stop("OUTSIDE_PAGE")
    if (
        not context(q, w.raw_text)
        or (q.currency and key(r.currency) != key(q.currency))
        or (q.basis and key(r.basis) != key(q.basis))
    ):
        return stop("UNIT_OR_SCOPE")
    if not local and (
        ((q.adapter == "campus_fee" or q.table_title or r.title) and key(r.title) != key(table.title_text))
        or (q.programme and not has(table.title_text, q.programme))
    ):
        return stop("WRONG_SECTION")
    if r.status == "absent":
        if (
            (r.row and key(r.row) != key(row))
            or entries
            or r.primary
            or r.cells
            or not ruled
            or table.flags
            or not q.row
            or not table.n_cols_rules
            or table.n_cols_gutters != table.n_cols_rules
        ):
            return stop("ABSENCE_NOT_ESTABLISHED")
        observed = [c for c in w.cells if c.table_id == table.table_id]
        if q.column and not any(key(c.col) == key(q.column) for c in observed):
            return stop("ABSENCE_NOT_ESTABLISHED")
        if any(not key(c.row) or not key(c.col) for c in observed) or any(
            sum(x.bbox.y0 == c.bbox.y0 for x in observed) != table.n_cols_rules for c in observed
        ):
            return stop("ABSENCE_NOT_ESTABLISHED")
        return Evidence(**(base | dict(clear_scope=True, closure="CLOSED", dual_absence=True)))
    if not entries or key(r.row) != key(row) or (r.column and key(column) != key(r.column)):
        return stop("WRONG_ROLE")
    base.update(primary=r.primary, n_cols_reader=len(r.cells))
    if not local and any(key(c.column) != key(v.col) for c, (_, v) in zip(r.cells, entries)):
        return stop("HEADER_PATH")
    if inventory and (
        len(r.cells) != len(entries)
        or table.n_cols_gutters != len(entries)
        or (ruled and table.n_cols_rules != len(entries))
    ):
        return stop("COUNT_MISMATCH")
    selected = [
        (j, address, c)
        for j, (address, c) in enumerate(entries)
        if not column or key(column) == key(c.col)
    ]
    if q.mode != "common" and len(selected) != 1:
        return stop("UNBOUND_COLUMN")
    if q.mode != "common" and q.mode != "question" and not key(column):
        return stop("NEED_COLUMN", need_column=True)
    if q.mode == "common" and (len(selected) < 2 or q.adapter != "campus_fee"):
        return stop("NONCOMPARABLE")
    if (
        not local
        and inventory
        and [key(v.column) for v in r.cells] != [key(c.col) for _, c in entries]
    ):
        return stop("HEADER_ORDER")
    slots = []
    for j, address, c in selected:
        if j >= len(r.cells):
            return stop("MISSING_POSITION")
        proposed = r.cells[j]
        if key(c.col) != key(proposed.column) or proposed.note:
            return stop("HEADING_OR_NOTE")
        if not local and (
            not c.header_path
            or key(c.header_path[-1]) != key(c.col)
            or (
                proposed.header_path
                and list(map(key, c.header_path)) != list(map(key, proposed.header_path))
            )
            or (c.section and key(c.section) != key(table.title_text))
        ):
            return stop("HEADER_PATH")
        if proposed.scale_text and key(proposed.scale_text) != key(q.currency):
            return stop("SCALE")
        if proposed.sign:
            value = amount(q.adapter, proposed.raw)
            if value is None:
                return stop("SIGN")
            n = value[0] if isinstance(value, tuple) else value
            if proposed.sign != ("zero" if n == 0 else "negative" if n < 0 else "positive"):
                return stop("SIGN")
        comparable = any(has(c.col, v) for v in ("plan", "category", "group", "cohort"))
        slots.append(
            Slot(
                address=address,
                bbox=c.bbox,
                patram=proposed.raw,
                witness=c.raw,
                column=c.col,
                unit=q.currency,
                period=q.basis,
                supported=bool(c.raw and proposed.raw),
                header_path=c.header_path,
                comparable_kind="category" if comparable else None,
            )
        )
    ids = [s.address for s in slots]
    return Evidence(
        **(
            base
            | dict(
                closure="CLOSED", clear_scope=True, slots=slots, worlds=[ids], primary_addresses=ids
            )
        )
    )


class RealReconciler:
    """Pipeline-compatible reconciler delegating to reconcile.build."""

    def build(self, request, page, reads, witness, adapter):
        return build(request, page, reads, witness, adapter)
