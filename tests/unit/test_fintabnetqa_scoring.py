"""Public synthetic fixtures only. No benchmark questions or reference answers."""
from types import SimpleNamespace

import pytest

from scripts import score_fintabnetqa as benchmark


def test_worker_pairs_must_be_complete_and_unique():
    q = dict(run_id="demo", request_id="example", page_hash="a" * 64)
    tasks = [dict(request=q)]
    records = [dict(**q, origin="model", status="unclear", arm=a, prompt_id=p)
               for a, p in [("B0", "direct"), ("B1", "block_json")]]
    assert len(benchmark.index_reads(records, tasks)) == 2
    for invalid in [records[:1], records + records[:1],
                    [records[0], dict(records[1], page_hash="b" * 64)]]:
        with pytest.raises(ValueError):
            benchmark.index_reads(invalid, tasks)


@pytest.mark.parametrize("second,expected", [
    ("$12345.00", "ACCEPT"), ("12345", "REVIEW"), ("$12346", "REVIEW"), (None, "REVIEW")
])
def test_agreement_and_printed_unit(monkeypatch, second, expected):
    def run(q, page, reads, witness, arm, policy):
        value = {"B0": "$12,345", "B1": second, "S": None}[arm]
        return SimpleNamespace(model_dump=lambda **kw: {
            "status": "ACCEPT" if value else "REVIEW", "value": value, "reasons": []
        })

    monkeypatch.setattr(benchmark, "run", run)
    results = benchmark.predictions(None, None, {}, None, {})
    assert results["ask_twice"]["status"] == expected
    counts = benchmark.scores({"demo": results}, {"demo": {"printed": "$12,345"}})
    assert all(sum(c.values()) == 1 for c in counts.values())
    assert counts["B0"]["RIGHT"] == 1
    assert counts["S"]["REVIEW"] == 1
    assert counts["B1"]["WRONG"] == int(second in ("12345", "$12346"))
