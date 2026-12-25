from types import SimpleNamespace

import pytest

from post_freeze.notice_check import notice_check
from rowsure.arms import run
from rowsure.fault_inject import make_clean_case


@pytest.mark.parametrize("printed,expected", [
    ("2026-27", "ACCEPT"), ("2026–27", "ACCEPT"), ("2026-2027", "ACCEPT"),
    ("2026 fee 27,250", "REVIEW"), ("2026-27,250", "REVIEW"),
    ("2025-26 and 2026-27", "ACCEPT"), ("2025-26", "REVIEW"),
])
def test_notice_only_vetoes(printed, expected):
    q, page, read, w, *_ = make_clean_case(0)
    decision = run(q, page, {"B1": read}, w, "S")
    assert decision.status == "ACCEPT"
    req = SimpleNamespace(table_title="Girls hostel fees 2026-27")
    w.raw_text = "Girls hostel fees " + printed
    result = notice_check(decision, req, w)
    assert result.status == expected
    if expected == "REVIEW":
        assert result.value is None and not result.sources
        assert result.reasons == ["NOTICE_NOT_CONFIRMED"]
    for status in ("REVIEW", "ABSTAIN"):
        held = decision.model_copy(update=dict(status=status, value=None, sources=[]))
        assert notice_check(held, req, w) is held
    assert decision.status == "ACCEPT"
