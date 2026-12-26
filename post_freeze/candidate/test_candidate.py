"""In-memory counterexamples. No changes to the frozen test tree."""

from dataclasses import replace
from types import SimpleNamespace

import cv2
import numpy as np

from .replay import verify
from .layout_v2 import Cell, project, straighten
from .verifier_v2 import scope, value
from rowsure.fault_inject import make_clean_case


def fixture():
    q, page, reader, *_ = make_clean_case(0)
    heading = f"{q.table_title} INR per semester"
    c = Cell(
        "page/t1/r1/c1",
        q.row,
        [q.column],
        reader.primary,
        (20, 20, 50, 50),
        (1, 20, 20, 50),
        [],
        True,
        heading,
        heading,
        False,
    )
    layout = SimpleNamespace(page=page, cells=[c], page_text=heading, words=[])
    return q, layout, reader


def test_address_independent_of_equal_values():
    q, layout, r = fixture()
    c = layout.cells[0]
    layout.cells.append(replace(c, address="page/t1/r1/c2", path=["Plan B"]))
    assert verify(q, layout, r)[2].source == c.address
    layout.cells.append(replace(c, address="page/t2/r1/c1", printed="999"))
    assert all(x.status == "REVIEW" for x in verify(q, layout, r))


def test_conflict_does_not_change_ocr():
    q, layout, r = fixture()
    for update in [
        {"primary": "18"},
        {"title": "Table X " + q.table_title},
        {"row": q.row + " deposit"},
        {"basis": "year"},
        {"currency": "USD"},
    ]:
        o, a, b = verify(q, layout, r.model_copy(update=update))
        assert o.status == "ACCEPT" and a.status == b.status == "REVIEW"
    for update in [{"mode": "common", "column": None}, {"is_table_crop": True}]:
        assert all(d.status == "REVIEW" for d in verify(q.model_copy(update=update), layout, r))
    layout.cells[0].geometry = False
    assert all(d.status == "REVIEW" for d in verify(q, layout, r))


def test_scope_association_and_conflict():
    q, layout, _ = fixture()
    near = q.table_title + " Girls 2025-26 INR per semester"
    whole = near + " Boys 2026-27"
    target = q.model_copy(update={"table_title": q.table_title + " Girls 2025-26"})
    assert scope(target, near, whole)
    assert not scope(target, whole, whole)
    assert not scope(target, layout.page_text, whole)
    assert not scope(q, layout.page_text + " per year", whole)
    assert not scope(q, layout.page_text.replace("INR", ""), layout.page_text)
    generic = q.model_copy(update={"adapter": "generic_lookup", "basis": None, "programme": None})
    assert all(d.status == "REVIEW" for d in verify(generic, layout, fixture()[2]))


def test_currency_and_footprints():
    for mark in ("$", "₹"):
        assert value("generic_lookup", mark + "1,234") != value("generic_lookup", "1,234")
    assert value("generic_lookup", "$१,२३४") == value("generic_lookup", "$1,234")
    gray = np.full((400, 600), 255, np.uint8)
    for y in range(50, 360, 50):
        cv2.line(gray, (30, y), (560, y), 0, 2)
    skew = cv2.warpAffine(
        gray, cv2.getRotationMatrix2D((300, 200), 2, 1), (600, 400), borderValue=255
    )
    _, mat, angle = straighten(skew)
    assert abs(angle + 2) < 0.25
    a = (100, 100, 200, 150)
    b = project(project(a, mat, 600, 400), cv2.invertAffineTransform(mat), 600, 400)
    assert np.max(np.abs(np.subtract(a, b))) <= 6
