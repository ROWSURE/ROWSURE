from scripts.check_common import scenarios


def test_comparisons():
    results = dict(scenarios())
    assert len(results) == 8
    for name, row in results.items():
        assert row["I"] == "REVIEW"
        assert (row["F"] == "ACCEPT") == (name in {"equal", "hidden column", "shared misread"})
    assert results["extra column"]["G"] == "ACCEPT"
