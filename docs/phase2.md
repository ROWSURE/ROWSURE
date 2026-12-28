# Initial pilot | Phase 2

This historical run measured the original verifier on 48 fictional requests. It released no answers through S. The [corrected development replay](../REPORT.md) reused those reads after changes to OCR matching, structured response recovery and verification. Use the [results index](README.md) for the shipped system.

[Aggregate counts](phase-2-counts.json) · [Audit script](../scripts/audit_development.py) · [Historical Kaggle workflow](kaggle.md)

## Why these results are exploratory

We tested 24 related pairs of fictional fee pages. Each of the 48 questions asked for one named column, with 40 supported amounts and eight missing rows. The earlier 48 common-mode pages used simulated proposals and are excluded. This sample cannot establish performance on independent institutions, Hindi documents or camera captures.

Both submissions covered the same 48 questions. They agreed on answerability in 40 cases and agreed on the entire label in zero. The second submission transcribed the chosen cells correctly but selected different locations. Before inference we used the exact generated table, row and column to resolve the reference, checked it against the generator key and obtained the same 48 labels as the first submission. There was no third human adjudicator. This protocol differs from the planned human evaluation. These pages are development evidence only.

## What the system returned

Each row below uses the same 48 requests. Released is the sum of correct and wrong. Yield is correct releases divided by 48. Risk is wrong releases divided by releases. A dash means that no answer was released, so risk is undefined. All eight branches recorded zero abstentions. A review also withholds the amount, but indicates unresolved evidence.

| Method | Released | Correct | Wrong | Review | Coverage | Yield | Risk |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 direct Patram | 33 | 29 | 4 | 15 | 68.8% | 60.4% | 12.1% |
| B1 structured Patram | 10 | 8 | 2 | 38 | 20.8% | 16.7% | 20.0% |
| O OCR alone | 15 | 15 | 0 | 33 | 31.3% | 31.3% | 0/15 |
| S local checks | 0 | 0 | 0 | 48 | 0% | 0% | — |
| U unique path | 0 | 0 | 0 | 48 | 0% | 0% | — |
| I column inventory | 0 | 0 | 0 | 48 | 0% | 0% | — |
| F full verifier | 0 | 0 | 0 | 48 | 0% | 0% | — |
| G common without inventory | 0 | 0 | 0 | 48 | 0% | 0% | — |

The direct and structured controls are scored on the amount. Neither control certifies a physical source. All 15 OCR releases also matched the reference source. Review counts include malformed responses and answers outside the accepted amount grammar. We kept every fault in the denominator.

## What went wrong

**Missing rows caused every wrong release.** B0 released a wrong answer on four of eight missing rows. B1 did so on two of eight. These six errors occurred across five distinct pages. Matching each wrong value to the fictional source showed four matches in a similarly named row and two in the other programme’s table. This identifies where the amount occurs, without claiming to know how the model selected it. The direct prompt omitted the table title. On pages with both PG and UG tables, this is a material limitation.

**The structured response often omitted the row.** Of 47 parseable B1 responses, 42 contained only one cell. The primary field contained a number 10 times, a column name 25 times, a row label once and null 11 times. One more response contained trailing JSON and was preserved as a parse fault. The verifier requires a row in physical order. We did not treat a heading as a number, guess missing cells or fix malformed JSON. Compared with B0, B1 lost 24 correct releases and gained three, a net loss of 21.

| First recorded reason for F review | Pages |
|---|---:|
| Header path mismatch | 15 |
| Column counts disagree | 13 |
| Table selection did not identify exactly one match | 12 |
| Duplicate or unresolved headings | 4 |
| Requested role unsupported | 3 |
| Structured reader fault | 1 |

The counts sum to 48. They describe the first failed check. A later check may also have failed. All 15 OCR releases reached a header mismatch in F. The model had provided one cell on each of those pages.

| Layout, 12 pages each | B0 correct / wrong | B1 correct / wrong | OCR correct / wrong |
|---|---:|---:|---:|
| Two categories under a merged heading | 10 / 1 | 5 / 1 | 0 / 0 |
| Six to fourteen groups under a merged heading | 9 / 1 | 0 / 0 | 0 / 0 |
| Separate PG and UG tables | 0 / 2 | 3 / 1 | 5 / 0 |
| Rent, deposit, services and total | 10 / 0 | 0 / 0 | 10 / 0 |


## Execution and interpretation

The run used two Tesla T4 GPUs in FP16 with sampling disabled. Generation took 211.7 seconds for B0 and 542.2 seconds for B1. The original replay reproduced the saved predictions and arm metrics. The labels, logs and raw model responses remain private.

The [subsequent prompt study](../release/post_freeze/prompt_study/README.md) evaluated alternative formats on a separate fictional sample. These results cannot establish safety on unseen institutional notices.
