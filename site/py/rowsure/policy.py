"""Pure decision gate on bound, versioned evidence."""

from rowsure.amounts import parse
from rowsure.contracts import Decision, Evidence


def decide(e: Evidence, config: dict) -> Decision:
    meta = {k: getattr(e, k) for k in ("run_id", "page_hash", "arm", "request_id")}

    def result(status, reason, value=None, sources=None):
        return Decision(**meta, status=status, value=value, reasons=[reason], sources=sources or [])

    if e.fault:
        return result("REVIEW", "FAULT")
    if e.need_column:
        return result("REVIEW", "NEED_COLUMN")
    if not e.clear_scope and e.closure_reasons:
        return result("REVIEW", e.closure_reasons[0])
    if e.hard_conflict or not e.clear_scope:
        return result("REVIEW", "CONFLICT_OR_SCOPE")
    if e.is_table_crop or e.readings_agree is False or e.support in ("CONFLICT", "UNREADABLE"):
        return result("REVIEW", "UNSAFE_EVIDENCE")
    if e.closure != "CLOSED":
        return result("REVIEW", "OPEN_SCOPE")
    if e.closure_basis == "GAPS_ONLY" and e.adapter == "campus_fee":
        return result("REVIEW", "NO_GRID")
    if e.closure_basis is None:
        return result("REVIEW", "MISSING_CLOSURE")
    if e.dual_absence:
        if e.slots or e.worlds or e.primary is not None or e.primary_addresses:
            return result("REVIEW", "CONFLICTING_ABSENCE")
        return result("ABSTAIN", "ABSENT")
    if not 1 <= len(e.slots) <= 16 or not 1 <= len(e.worlds) <= 32:
        return result("REVIEW", "NO_OR_EXCESS_EVIDENCE")
    ids = [slot.address for slot in e.slots]
    if len(ids) != len(set(ids)) or any(not w or len(w) != len(set(w)) for w in e.worlds):
        return result("REVIEW", "ADDRESS")
    if set(ids) != set().union(*e.worlds):
        return result("REVIEW", "UNACCOUNTED_SLOT")
    if e.mode == "common":
        if e.arm not in config.get("common_arms", ("S", "F")) or not config.get(
            "allow_common", True
        ):
            return result("REVIEW", "UNIQUE_ONLY")
        if len(ids) < 2 or len({(s.column or "").strip().casefold() for s in e.slots}) != len(ids):
            return result("REVIEW", "NEED_DISTINCT_COLUMNS")
        if any(len(world) < 2 for world in e.worlds):
            return result("REVIEW", "INCOMPLETE_WORLD")
        if e.arm == "F" and e.n_cols_reader != len(ids):
            return result("REVIEW", "INVENTORY")
        kinds = {s.comparable_kind for s in e.slots}
        if None in kinds or len(kinds) != 1:
            return result("REVIEW", "NONCOMPARABLE_COLUMNS")
    elif len(ids) != 1 or any(len(w) != 1 for w in e.worlds):
        return result("REVIEW", "ROLE_UNCERTAIN")
    if any(
        not s.column or not s.column.strip() or e.adapter == "campus_fee" and not s.period
        for s in e.slots
    ):
        return result("REVIEW", "MISSING_ROLE")
    for i, s in enumerate(e.slots):
        for other in e.slots[:i]:
            a, b = s.bbox, other.bbox
            if min(a.x1, b.x1) > max(a.x0, b.x0) and min(a.y1, b.y1) > max(a.y0, b.y0):
                return result("REVIEW", "OVERLAPPING_SOURCES")
    values = []
    for slot in e.slots:
        value = parse(e.adapter, slot.patram)
        if not slot.supported or slot.column is None or value is None:
            return result("REVIEW", "UNSUPPORTED")
        if value != parse(e.adapter, slot.witness):
            return result("REVIEW", "VALUE_CONFLICT")
        if e.adapter == "campus_fee" and (
            slot.unit != "INR" or slot.period not in ("admission", "semester", "year")
        ):
            return result("REVIEW", "UNSUPPORTED_UNIT_OR_PERIOD")
        values.append((value, slot.unit, slot.period))
    if len(set(values)) != 1:
        return result("REVIEW", "DISTINCT_OUTCOMES")
    if parse(e.adapter, e.primary) != values[0][0]:
        return result("REVIEW", "NO_PRIMARY_MATCH")
    if sorted(e.primary_addresses) != sorted(ids):
        return result("REVIEW", "SOURCE_MISMATCH")
    return result("ACCEPT", "COMMON" if e.mode == "common" else "BOUND", e.primary, sorted(ids))
