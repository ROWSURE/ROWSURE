"""Separate common-mode fixture exercise. No changes to the 48 primary questions."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rowsure.arms import replay
from rowsure.contracts import Read, Witness
from rowsure.fakes import load_case, load_request_page


def scenarios():
    for case in (
        "equal",
        "different",
        "unreadable",
        "note",
        "edge",
        "extra column",
        "hidden column",
        "shared misread",
    ):
        q, p = load_request_page("common")
        fixture = load_case("common")
        w = Witness.model_validate(fixture["witness"])
        w.raw_text = "UG INR semester"
        r = Read.model_validate(fixture["read"])
        r.arm = "B1"
        if case == "different":
            w.cells[1].raw = r.cells[1].raw = "13,500"
        if case == "unreadable":
            w.cells[1].raw = None
        if case == "note":
            r.cells[1].note = "only with a scholarship"
        if case == "edge":
            w.tables[0].flags = ["EDGE"]
        if case == "extra column":
            w.tables[0].n_cols_rules = 3
        if case == "shared misread":
            for c in r.cells + w.cells:
                c.raw = "17,000"
            r.primary = "17,000"
        result = replay(q, p, {"B1": r}, w)
        yield case, {a: result[a].status for a in ("I", "F", "G")}


if __name__ == "__main__":
    for name, row in scenarios():
        print(name, row)
