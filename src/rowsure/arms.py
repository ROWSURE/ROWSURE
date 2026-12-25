"""Replay precomputed reads. No policy can retry a failed arm or alter another arm."""

from rowsure.contracts import Decision, Read, Witness
from rowsure.reconcile import _column_matches, build, matching, meta, select
from rowsure.adapters import amount, column_key, context, key, programme_matches
from rowsure.policy import decide
from rowsure.reader import recover_primary

ARMS = ("B0", "B1", "O", "S", "U", "I", "F", "G")


def run(q, page, reads, witness, arm, config=None):
    q = q.model_copy(update={"arm": arm})
    config = config or {}

    def result(status, reason, value=None, source=None):
        return Decision(
            **meta(q),
            status=status,
            reasons=[reason],
            value=value,
            sources=[source] if source else [],
        )

    def review(reason):
        return result("REVIEW", reason)

    try:
        if not matching(q, page) or page.page_id != q.page_id:
            return review("PROVENANCE")
        if arm != "O":
            origin = "B0" if arm == "B0" else "B1"
            source = reads[origin]
            r = Read.model_validate(source.model_dump() if isinstance(source, Read) else source)
            if r.arm != origin or not matching(q, r):
                return review("PROVENANCE")
            if r.fault or r.hit_cap:
                return review("READER_FAULT")
            if origin == "B1":
                r = recover_primary(q, r)
        if arm not in ("B0", "B1"):
            w = Witness.model_validate(
                witness.model_dump() if isinstance(witness, Witness) else witness
            )
            if not matching(q, w) or w.status != "read" or w.fault:
                return review("WITNESS_FAULT")
        if q.mode == "specific" and not key(q.column):
            return review("NEED_COLUMN")
        if arm in ("B0", "B1"):
            if r.status == "absent" and r.primary is None:
                return result("ABSTAIN", "NATIVE_ABSENCE")
            if r.status != "ok" or amount(q.adapter, r.primary) is None:
                return review("NO_CANDIDATE")
            # Reader-only trace reference. This does not assert a physical source.
            return result("ACCEPT", "UNVERIFIED_CONTROL", r.primary, f"read/{q.request_id}/{arm}")
        if arm == "O":
            try:
                t, entries = select(q, w, q.row, q.table_title, column=q.column)
            except ValueError as exc:
                return review(str(exc))
            table_flags = set(t.flags)
            if q.mode != "common":
                table_flags.discard("LABEL_REPEATED")
            if not context(q, w.raw_text) or table_flags:
                return review("OCR_SCOPE")
            if q.mode == "common":
                values = [amount(q.adapter, c.raw) for _, c in entries]
                if (
                    len(entries) < 2
                    or len(entries) != t.n_cols_rules
                    or len(entries) != t.n_cols_gutters
                    or not programme_matches(t.title_text, q.programme)
                    or None in values
                    or len(set(values)) != 1
                    or any(c.flags for _, c in entries)
                    or any(
                        not c.header_path
                        or column_key(c.header_path[-1]) != column_key(c.col)
                        or any("*" in part for part in c.header_path)
                        for _, c in entries
                    )
                ):
                    return review("OCR_AMBIGUOUS")
                return Decision(
                    **meta(q),
                    status="ACCEPT",
                    reasons=["OCR_ONLY"],
                    value=entries[0][1].raw,
                    sources=sorted(a for a, _ in entries),
                )
            hits = [(a, c) for a, c in entries if not q.column or _column_matches(q.column, c)]
            if len(hits) != 1 or hits[0][1].flags or amount(q.adapter, hits[0][1].raw) is None:
                return review("OCR_AMBIGUOUS")
            return result("ACCEPT", "OCR_ONLY", hits[0][1].raw, hits[0][0])
        e = build(q, page, [r], w, q.adapter)
        params = dict(config)
        params.setdefault("common_arms", ["S", "F", "G"])
        return decide(e, params)
    except (
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
        TimeoutError,
        RuntimeError,
        IndexError,
    ):
        return review("MODULE_FAULT")


def replay(q, page, reads, witness, config=None):
    return {a: run(q, page, reads, witness, a, config) for a in ARMS}
