# Phase 2 development results

**24 December 2026. Decision at P4 — hold automatic release.** We completed the 96-call development run. Our full verifier sent every request to review. It produced no usable answers. We can continue integrating review, source inspection and replay. We have no basis for promoting column inventory or common mode.

[One-page decision](RowSure-Phase-2.docx) · [Machine-readable counts](phase-2-counts.json) · [Reproduction script](../scripts/audit_development.py) · [Runbook](README.md)

## Why these results are exploratory

We tested 24 related pairs of fictional fee pages. Each of the 48 questions asked for one named column, with 40 supported amounts and eight missing rows. The earlier 48 common-mode pages used simulated proposals and are excluded. This sample cannot establish performance on independent institutions, Hindi documents or camera captures.

Both submissions covered the same 48 questions. They agreed on answerability in 40 cases and agreed on the entire label in zero. The second submission transcribed the chosen cells correctly but selected different locations. Before inference we used the exact generated table, row and column to resolve the reference, checked it against the generator key and obtained the same 48 labels as the first submission. There was no third human adjudicator. This protocol differs from the planned human evaluation. Preserve both originals and keep this batch out of calibration and blind testing.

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

## P4 decision and next experiment

- B1 made wrong releases on two distinct parents, which meets the minimum error count for inspecting the gate. U already held every request. I prevented **zero** additional wrong releases and lost zero correct ones. The plan requires blocks on at least two parents. Hold inventory.
- There were zero common questions. F cannot demonstrate the required three gains. The separate safety audit has not passed. Hold common mode.
- OCR alone returned 15 correct answers while F returned none. Use OCR as a comparator and as evidence for review. The project requires support for a model-proposed amount, so OCR cannot silently supply a replacement.
- We also tested two exploratory agreement filters **after** seeing the results. Matching B0 to an accepted OCR amount kept 10 correct releases. Restricting B1 to one matching cell, role, numeric primary and OCR amount kept three. Neither produced an observed wrong release or beat OCR alone for yield. Neither filter changes the frozen eight branches.
- The [next prompt candidate](../prompts/block_table_candidate.txt) asks for all physical columns, the exact requested row, explicit absence and a numeric primary copied from the selected cell. It has not run on Patram. Test it separately on fresh development pairs while holding the policy, images and model revision constant across candidates. Record missing-row errors, full-row compliance, correct yield and reviews before choosing any change. A separate direct comparison should add the table title to B0. Do not combine the two changes in a single comparison.

## Execution and reproducibility

The Kaggle log records two Tesla T4 GPUs and the saved ZIP at 1,004.1 seconds (16 min 44 s) from startup. The last log event is at 1,014.3 seconds. The returned settings record FP16, sampling off, PyTorch 2.11.0+cu130, CUDA 13.0, Transformers 4.57.6 and Patram revision `02bef1fe7f87ee19288aacca852a7314567e3d96`. Aggregate generation times were 211.7 seconds for B0 and 542.2 seconds for B1. The log contains dependency warnings about Gradio, its client and Diffusers. The worker finished with 96 records. Keep that environment isolated when reproducing the run.

We checked both ZIP entries, task and reference checksums, one read per prompt per page, image matches, model settings, the raw responses and the stored OCR records. The replay produced byte-identical frozen predictions and the same per-item ledger and arm metrics. Coverage equals correct yield plus wrong releases divided by all requests for every branch.

For an authorised local copy of this batch, run the following from the repository root with the CPU dependencies. It makes no network or model calls.

~~~sh
python scripts/audit_development.py
~~~

The script expects the preserved private development batch, its input ZIP, protocol, reference seal, original result ZIP and frozen evaluation in `private/development-run`, plus the matching OCR file in `private/main-linux-fast`. It verifies the original replay, checks each saved response, then calculates the separate diagnostics. The private outputs include `audit.json` and `wrong-releases.json`. Only aggregate counts are published. The machine-readable counts use the same data as the private audit. The source ZIP, log, reader files, individual predictions and reference labels stay off GitHub.

This closes the development experiment with a hold decision. It does not establish a best prompt, GPU restart recovery, independently adjudicated results, unseen-data readiness or human study results.
