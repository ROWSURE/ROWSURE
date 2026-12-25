"""Bind logical requests to physical addresses before looking at any proposed value."""

import re

from rowsure.adapters import (
    amount, column_key, context, has, key, label_key, programme_matches, read_scope_matches,
    serial_column, title_key,
)
from rowsure.contracts import Evidence, Slot, Fault
from rowsure.locate import overlap
from rowsure.reader import parse_structured, recover_primary


def meta(q):
    return dict(run_id=q.run_id, page_hash=q.page_hash, request_id=q.request_id, arm=q.arm)


def matching(q, r):
    return (r.run_id, r.page_hash, getattr(r, "request_id", q.request_id)) == (
        q.run_id,
        q.page_hash,
        q.request_id,
    )


def _title_matches(left, right):
    a, b = title_key(left).split(), title_key(right).split()
    if not a or not b:
        return False
    if a == b:
        return True
    tokens_a, tokens_b = set(a), set(b)
    # Do not collapse adjacent years or named table identifiers into one title.
    numbers_a = {t for t in tokens_a if t.isdecimal()}
    numbers_b = {t for t in tokens_b if t.isdecimal()}
    if numbers_a and numbers_b and numbers_a != numbers_b:
        return False
    if _different_table_ids(a, b):
        return False
    small, large = sorted((a, b), key=len)
    contained = len(small) >= 2 and any(large[i : i + len(small)] == small for i in range(len(large)))
    shared = tokens_a & tokens_b
    return contained or (len(shared) >= 3 and len(shared) / len(tokens_a | tokens_b) >= 0.8)


def _different_table_ids(a, b):
    def identifiers(tokens):
        return set(re.findall(r'\btable ([a-z]|\d+)\b', ' '.join(tokens)))

    left, right = identifiers(a), identifiers(b)
    return bool(left and right and left != right)


def _column_matches(column, cell):
    target = column_key(column)
    paths = {column_key(' '.join(cell.header_path[i:])) for i in range(len(cell.header_path))}
    return bool(target and target in paths | {column_key(cell.col)})


def _recorded_target(read):
    # block_json permits a named target. A singleton in a row-transcription
    # prompt or an inventory stored as table HTML is insufficient evidence.
    if read.prompt_id != 'block_json' or read.table_html or not read.raw_text:
        return False
    try:
        parsed, _ = parse_structured(read.raw_text)
    except (ValueError, TypeError):
        return False
    return parsed['cells'] == read.cells


def _bounded_value(table, cell):
    return bool(table.rules_x and not cell.flags
                and cell.bbox.x0 in table.rules_x and cell.bbox.x1 in table.rules_x)


def _conflicting_title(title, seen):
    expected, actual = title_key(title).split(), title_key(seen).split()
    roles = {'ug': 'ug', 'undergraduate': 'ug', 'pg': 'pg', 'postgraduate': 'pg'}
    expected_roles = {roles[token] for token in expected if token in roles}
    actual_roles = {roles[token] for token in actual if token in roles}
    expected_years = {t for t in expected if t.isdecimal() and len(t) == 4}
    actual_years = {t for t in actual if t.isdecimal() and len(t) == 4}
    return (
        (expected_roles and actual_roles and not expected_roles & actual_roles)
        or (expected_years and actual_years and not expected_years & actual_years)
        or _different_table_ids(expected, actual)
    )


def select(q, w, row, title, *, column=None, candidate=None):
    normalized = title_key(title)
    tables = [t for t in w.tables if normalized and title_key(t.title_text) == normalized]
    if not tables:
        tables = [t for t in w.tables if _title_matches(title, t.title_text)]
    if len(tables) != 1:
        target_value = amount(q.adapter, candidate)
        row_only = not column and q.mode == 'row'
        row_label = label_key(row)
        if target_value is None or not row_label or not (column or row_only):
            raise ValueError("TABLE_NOT_UNIQUE")
        hits = [c for c in w.cells if label_key(c.row) == row_label
                and (row_only or _column_matches(column, c))]
        if len(hits) != 1 or amount(q.adapter, hits[0].raw) != target_value:
            raise ValueError("TABLE_NOT_UNIQUE")
        tables = [t for t in w.tables if t.table_id == hits[0].table_id]
        if len(tables) != 1 or _conflicting_title(title, tables[0].title_text):
            raise ValueError("TABLE_NOT_UNIQUE")
    t = tables[0]
    all_cells = [c for c in w.cells if c.table_id == t.table_id]
    if not all_cells:
        raise ValueError("NO_CELLS")
    y_positions = sorted({c.bbox.y0 for c in all_cells})
    cells = sorted([c for c in all_cells if label_key(c.row) == label_key(row)], key=lambda c: c.bbox.x0)
    if not cells:
        return t, []
    if len({c.bbox.y0 for c in cells}) != 1:
        raise ValueError("LABEL_REPEATED")
    if len(cells) > 16:
        raise ValueError("ROW_NOT_UNIQUE")
    cols = [column_key(' '.join(c.header_path)) or column_key(c.col) for c in cells]
    if column and sum(_column_matches(column, c) for c in cells) > 1:
        raise ValueError("LABEL_REPEATED")
    if not column and (not all(cols) or len(set(cols)) != len(cols)):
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
    r = recover_primary(q, reads[0])
    if r.fault or w.fault or r.hit_cap or w.status != "read":
        return stop("FAULT", fault=r.fault or w.fault or Fault(code="READ_FAILED"))
    if q.mode == "specific" and not key(q.column):
        return stop("NEED_COLUMN", need_column=True)
    if r.status not in ("ok", "absent") or q.is_table_crop:
        return stop("UNCLEAR")
    if r.status == "ok" and amount(adapter, r.primary) is None:
        return stop("NO_CANDIDATE")
    row = q.row or r.row
    column = q.column or (r.column if q.mode == "question" else None)
    if q.mode == "question":
        mentions = [c.column for c in r.cells if has(q.question, c.column)]
        if len(mentions) != 1 or column and column_key(column) != column_key(mentions[0]):
            return stop("UNBOUND_QUESTION")
        column = mentions[0]
    if not key(row) or (
        q.mode == "question" and (not has(q.question, row) or not has(q.question, column))
    ):
        return stop("UNBOUND_QUESTION")
    try:
        table, entries = select(q, w, row, q.table_title or r.title, column=column, candidate=r.primary)
    except ValueError as exc:
        return stop(str(exc))
    ruled = table.n_cols_rules is not None
    base["closure_basis"] = "LINES_AND_GAPS" if ruled else "GAPS_ONLY"
    inventory = q.arm in ("I", "F")
    local = q.arm == "S"
    if not ruled and q.adapter == "campus_fee":
        return stop("NO_GRID")
    value_entries = [(address, c) for address, c in entries if not serial_column(c.col)]
    selected = [(address, c) for address, c in value_entries if not column or _column_matches(column, c)]
    fatal = set(table.flags)
    if r.status == "ok" and q.mode != "common":
        fatal.discard("COUNT_MISMATCH")
        fatal.discard("LABEL_REPEATED")
        if len(selected) == 1:
            target = selected[0][1]
            # An incomplete frame elsewhere on the page does not open a cell
            # that has both of its own rules and an independently read value.
            if (_bounded_value(table, target) and q.row and column
                    and not re.search(r"\b(?:continued|contd|cont['’]?d)\b", table.title_text or '', re.I)
                    and amount(adapter, target.raw) == amount(adapter, r.primary)):
                fatal.discard("OPEN_SIDE")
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
    if not context(q, w.raw_text) or not read_scope_matches(r, q, w.raw_text):
        return stop("UNIT_OR_SCOPE")
    model_cells = [c for c in r.cells if not serial_column(c.column)]
    declared_target = (
        q.mode == 'specific' and len(model_cells) == 1 and len(selected) == 1 and bool(r.column)
        and _column_matches(r.column, selected[0][1]) and _column_matches(model_cells[0].column, selected[0][1])
    )
    target_title = declared_target and label_key(r.title) in {label_key(row), label_key(column)}
    reader_title = (
        _title_matches(r.title, table.title_text) or _title_matches(r.title, q.table_title)
        or target_title
        or (not r.title and not table.title_text and not q.table_title)
    )
    bound_row = entries[0][1].row if entries else None
    if not local and (
        ((q.adapter == "campus_fee" or q.table_title or r.title) and not reader_title)
        or not programme_matches(' '.join(filter(None, (table.title_text, bound_row))), q.programme)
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
        if q.column and not any(_column_matches(q.column, c) for c in observed):
            return stop("ABSENCE_NOT_ESTABLISHED")
        if any(not key(c.row) or not key(c.col) for c in observed) or any(
            sum(x.bbox.y0 == c.bbox.y0 for x in observed) != table.n_cols_rules for c in observed
        ):
            return stop("ABSENCE_NOT_ESTABLISHED")
        return Evidence(**(base | dict(clear_scope=True, closure="CLOSED", dual_absence=True)))
    column_agrees = not r.column or (len(selected) == 1 and _column_matches(r.column, selected[0][1]))
    if not entries or label_key(r.row) != label_key(row) or not column_agrees:
        return stop("WRONG_ROLE")
    base.update(primary=r.primary, n_cols_reader=len(model_cells))
    expected = len(value_entries)
    ruled_count_agrees = ruled and table.n_cols_rules in (expected, len(entries))
    gutters_agree = table.n_cols_gutters in (expected, len(entries))
    verified_projection = (
        declared_target and (target_title or _recorded_target(r)) and ruled_count_agrees
        and _bounded_value(table, selected[0][1])
    )
    if inventory and not verified_projection and (
        len(model_cells) != expected
        or (ruled and not ruled_count_agrees)
        or (not gutters_agree and (q.mode == 'common' or not ruled_count_agrees
                                   or not all(_bounded_value(table, c) for _, c in value_entries)))
    ):
        return stop("COUNT_MISMATCH")
    aligned = {}
    for cell in model_cells:
        matches = [address for address, physical in value_entries if _column_matches(cell.column, physical)]
        if len(matches) != 1 or matches[0] in aligned:
            return stop("HEADER_PATH")
        aligned[matches[0]] = cell
    if q.mode != "common" and len(selected) != 1:
        return stop("UNBOUND_COLUMN")
    if q.mode == "common" and (len(selected) < 2 or q.adapter != "campus_fee"):
        return stop("NONCOMPARABLE")
    if (
        not local
        and inventory
        and not verified_projection
        and list(aligned) != [address for address, _ in value_entries]
    ):
        return stop("HEADER_ORDER")
    slots = []
    for address, c in selected:
        if address not in aligned:
            return stop("MISSING_POSITION")
        proposed = aligned[address]
        if c.flags:
            return stop(c.flags[0])
        if proposed.note:
            return stop("HEADING_OR_NOTE")
        if not local and (
            not c.header_path
            or column_key(c.header_path[-1]) != column_key(c.col)
            or (
                proposed.header_path
                and column_key(' '.join(c.header_path)) != column_key(' '.join(proposed.header_path))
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
