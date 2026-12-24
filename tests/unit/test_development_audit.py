"""Synthetic regression checks for the development-only replay."""

import json

import pytest

from rowsure.contracts import Read, ReadCell, Fault
from rowsure.fakes import load_case, load_request_page
from scripts.audit_development import agreement, inspect_read, shape


def example():
    q, _ = load_request_page("specific")
    cell = ReadCell(column=q.column, raw="12,000", note=None)
    r = Read.model_validate(load_case("specific")["read"]).model_copy(
        update=dict(
            arm="B1",
            cells=[cell],
            title=q.table_title,
            row=q.row,
            column=q.column,
            basis=q.basis,
            currency=q.currency,
            primary="12000",
            status="ok",
            fence_stripped=False,
        )
    )
    raw = r.model_dump(
        include={"status", "title", "row", "column", "basis", "currency", "primary", "cells"}
    )
    r.raw_text = json.dumps(raw)
    return q, r, dict(status="ACCEPT", value="12,000", sources=["cell"])


def test_audit_primary():
    _, r, _ = example()
    inspect_read(r)
    assert shape(r) == "amount"
    for value, kind in [(None, "null"), (r.column, "column"), (r.row, "row"), ("12 3", "other")]:
        altered = r.model_copy(update={"primary": value})
        assert shape(altered) == kind
        with pytest.raises(ValueError):
            inspect_read(altered)


def test_parse_fault_preserved():
    _, r, _ = example()
    r.raw_text += " trailing data"
    with pytest.raises(ValueError):
        inspect_read(r)
    fault = r.model_copy(update={"status": "fault", "fault": Fault(code="PARSE_FAULT")})
    assert shape(fault) == "fault"
    inspect_read(fault)
    fault.raw_text = fault.raw_text.removesuffix(" trailing data")
    with pytest.raises(ValueError):
        inspect_read(fault)


def test_diagnostic_requires_exact_scope():
    q, r, o = example()
    assert agreement(q, r, o)
    assert agreement(q, r.model_copy(update={"arm": "B0"}), o)
    for field, value in [
        ("column", "unknown"),
        ("row", "other"),
        ("request_id", "other"),
        ("currency", "USD"),
        ("primary", r.column),
        ("primary", None),
        ("title", "other"),
        ("basis", "year"),
        ("cells", []),
        ("cells", r.cells * 2),
    ]:
        assert not agreement(q, r.model_copy(update={field: value}), o)
    for change in [dict(raw="12001"), dict(note="annual"), dict(column="other")]:
        assert not agreement(
            q, r.model_copy(update={"cells": [r.cells[0].model_copy(update=change)]}), o
        )
    for change in [dict(status="REVIEW"), dict(sources=[]), dict(value="120.00")]:
        assert not agreement(q, r, o | change)


def test_direct_text():
    _, r, _ = example()
    r.arm = "B0"
    r.raw_text = " 12000\n"
    inspect_read(r)
    r.primary = "999"
    with pytest.raises(ValueError):
        inspect_read(r)
