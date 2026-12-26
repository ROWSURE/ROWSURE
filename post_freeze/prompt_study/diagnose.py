"""Post-inference controls and aggregate-only diagnostics."""

from collections import Counter
from dataclasses import dataclass
from statistics import median, quantiles

from .load import require
from rowsure.contracts import Read, ReadCell
from rowsure.adapters import amount, key


@dataclass(frozen=True)
class Diagnostic:
    read: Read
    injected: bool = True

    def __post_init__(self):
        require(
            self.injected is True
            and self.read.origin == "injected"
            and self.read.prompt_id == "ideal_b1",
            "ideal isolation",
        )


def ideal_b1(q, item):
    vals = item["row_values"]
    g = item["gold"]
    require(vals is None or len(vals) == len(item["columns"]), "incomplete row")
    return Diagnostic(
        Read(
            run_id=q.run_id,
            page_hash=q.page_hash,
            arm="B1",
            request_id=q.request_id,
            prompt_id="ideal_b1",
            origin="injected",
            title=q.table_title,
            row=q.row,
            column=q.column,
            basis=q.basis,
            currency=q.currency,
            primary=g["value"] if g["answerable"] else None,
            status="ok" if g["answerable"] else "absent" if vals is None else "unclear",
            cells=[]
            if vals is None
            else [
                ReadCell(column=c, raw=v, note=None)
                for c, v in zip(item["columns"], vals, strict=True)
            ],
        )
    )


def timing(reads, html):
    calls = {}
    for r in reads:
        require(r.origin == "model" and r.elapsed_seconds is not None, "real calls only")
        calls[r.page_hash if html else r.request_id] = r
    values = [r.elapsed_seconds for r in calls.values()]
    total = sum(values)
    by_page = Counter()
    for r in calls.values():
        by_page[r.page_hash] += r.elapsed_seconds
    per_request = [r.elapsed_seconds / (3 if html else 1) for r in reads]
    return dict(
        unique_calls=len(values),
        request_records=len(reads),
        shared_records=len(reads) - len(values),
        capped_pages=len({r.page_hash for r in reads if r.hit_cap}),
        p50_page_s=round(median(by_page.values()), 3),
        p95_page_s=round(quantiles(by_page.values(), n=100, method="inclusive")[94], 3),
        p50_amortized_request_s=round(median(per_request), 3),
        p95_amortized_request_s=round(quantiles(per_request, n=100, method="inclusive")[94], 3),
        total_s=round(total, 3),
        mean_call_s=round(total / len(values), 3),
        amortized_s_per_request=round(total / len(reads), 3),
        p50_call_s=round(median(values), 3),
        p95_call_s=round(quantiles(values, n=100, method="inclusive")[94], 3),
        capped_calls=sum(bool(r.hit_cap) for r in calls.values()),
        capped_records=sum(bool(r.hit_cap) for r in reads),
        fault_records=sum(bool(r.fault) for r in reads),
    )


def ordered(read, item):
    vals = item["row_values"]
    return vals is not None and [
        (key(c.column), amount("campus_fee", c.raw)) for c in read.cells
    ] == [(key(c), amount("campus_fee", v)) for c, v in zip(item["columns"], vals, strict=True)]


def summarize(rows, truth):
    require(rows.keys() == truth.keys(), "outcome coverage")
    counts = Counter(r["status"] for r in rows.values())
    right = sum(r["correct"] for r in rows.values())
    wrong = sum(r["wrong"] for r in rows.values())
    reviews = Counter(r["reason"].split("+")[0] for r in rows.values() if r["status"] == "REVIEW")
    require(
        right + wrong == counts["ACCEPT"]
        and right + wrong + sum(reviews.values()) + counts["ABSTAIN"] == len(rows),
        "totals",
    )
    return dict(
        right=right,
        wrong=wrong,
        review=counts["REVIEW"],
        abstain=counts["ABSTAIN"],
        accuracy=round(right / (right + wrong), 6) if right + wrong else None,
        coverage=round((right + wrong) / len(rows), 6),
        amount_right=sum(r["amount_ok"] for r in rows.values()),
        source_checked=sum(r["source_ok"] is not None for r in rows.values()),
        source_right=sum(r["source_ok"] is True for r in rows.values()),
        trap_errors=sum(r["wrong"] and not truth[i]["gold"]["answerable"] for i, r in rows.items()),
        false_absence=sum(r["false_absence"] for r in rows.values()),
        missing_abstentions=sum(
            r["status"] == "ABSTAIN" and truth[i]["row_values"] is None for i, r in rows.items()
        ),
        first_review=dict(sorted(reviews.items())),
    )


def paired(before, after):
    require(before.keys() == after.keys(), "unpaired comparison")

    def count(field, x, y):
        return sum(before[i][field] == x and after[i][field] == y for i in before)

    return dict(
        gained=count("correct", False, True),
        lost=count("correct", True, False),
        new_errors=count("wrong", False, True),
        prevented_errors=count("wrong", True, False),
        both_correct=count("correct", True, True),
    )
