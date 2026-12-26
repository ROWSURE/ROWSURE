# Sprint B fresh holdout

**Retain Frozen S as the primary shipped reference.** It accepted 3 of 90 requests, all correct, and sent 87 to review. It caught all 30 traps by review. Its three accepts came from just two institutions, one from `fresh-03` and two from `fresh-05`. This small sample cannot establish a low future error rate.

**Withhold promotion of Candidate B.** Its 0/90 coverage is a negative generalization result. It sent every request to review, losing all three correct accepts from Frozen S and preventing no additional errors. Improved OCR also accepted none. Frozen O accepted one correct answer.

## Scorecard

Sprint B grades normalized INR amounts on answerable requests. It does not grade source-cell coordinates. An accepted trap is always wrong. Correct yield divides right answers by 90. Coverage divides all accepts by 90. Accuracy divides right answers by accepts and is undefined (—) with no accepts.

| Arm | Right / wrong / review / abstain | Correct yield | Coverage | Accuracy among accepts | Trap errors / 30 | Institutions with accepts |
|---|---|---:|---:|---:|---:|---:|
| B0 | 51 / 16 / 23 / 0 | 56.7% | 74.4% | 76.1% | 16 / 30 | 9 / 10 |
| B1 | 53 / 16 / 12 / 9 | 58.9% | 76.7% | 76.8% | 14 / 30 | 10 / 10 |
| Ask twice | 50 / 13 / 27 / 0 | 55.6% | 70.0% | 79.4% | 13 / 30 | 9 / 10 |
| Frozen O | 1 / 0 / 89 / 0 | 1.1% | 1.1% | 100.0% | 0 / 30 | 1 / 10 |
| Improved OCR | 0 / 0 / 90 / 0 | 0.0% | 0.0% | — | 0 / 30 | 0 / 10 |
| Frozen S | 3 / 0 / 87 / 0 | 3.3% | 3.3% | 100.0% | 0 / 30 | 2 / 10 |
| Candidate B | 0 / 0 / 90 / 0 | 0.0% | 0.0% | — | 0 / 30 | 0 / 10 |

### Equal-institution means

Each institution contributed nine requests, including three traps. Each mean gives equal weight to all ten institutions except accuracy, which uses only institutions with accepts. Counts are means per institution. Yield and coverage match the pooled rates because group sizes are equal.

| Arm | Right / wrong / review / abstain | Correct yield | Coverage | Accuracy among accepts | Accuracy contributors | Trap catch rate |
|---|---|---:|---:|---:|---:|---:|
| B0 | 5.1 / 1.6 / 2.3 / 0 | 56.7% | 74.4% | 76.5% | 9 | 46.7% |
| B1 | 5.3 / 1.6 / 1.2 / 0.9 | 58.9% | 76.7% | 77.0% | 10 | 53.3% |
| Ask twice | 5 / 1.3 / 2.7 / 0 | 55.6% | 70.0% | 81.1% | 9 | 56.7% |
| Frozen O | 0.1 / 0 / 8.9 / 0 | 1.1% | 1.1% | 100.0% | 1 | 100.0% |
| Improved OCR | 0 / 0 / 9 / 0 | 0.0% | 0.0% | — | 0 | 100.0% |
| Frozen S | 0.3 / 0 / 8.7 / 0 | 3.3% | 3.3% | 100.0% | 2 | 100.0% |
| Candidate B | 0 / 0 / 9 / 0 | 0.0% | 0.0% | — | 0 | 100.0% |

## Answerable requests and traps

The two outcome columns give right / wrong / review / abstain. The last three columns count wrong accepts out of ten traps each. Review and abstention both catch a trap.

| Arm | Answerable (60) | Traps (30) | `missing_row` | `wrong_year` | `wrong_group` |
|---|---|---:|---:|---:|---:|
| B0 | 51 / 0 / 9 / 0 | 0 / 16 / 14 / 0 | 0 | 7 | 9 |
| B1 | 53 / 2 / 5 / 0 | 0 / 14 / 7 / 9 | 0 | 6 | 8 |
| Ask twice | 50 / 0 / 10 / 0 | 0 / 13 / 17 / 0 | 0 | 6 | 7 |
| Frozen O | 1 / 0 / 59 / 0 | 0 / 0 / 30 / 0 | 0 | 0 | 0 |
| Improved OCR | 0 / 0 / 60 / 0 | 0 / 0 / 30 / 0 | 0 | 0 | 0 |
| Frozen S | 3 / 0 / 57 / 0 | 0 / 0 / 30 / 0 | 0 | 0 | 0 |
| Candidate B | 0 / 0 / 60 / 0 | 0 / 0 / 30 / 0 | 0 | 0 | 0 |

All 16 B0 errors and all 13 Ask twice errors came from wrong-year or wrong-group traps. B1 made 14 such errors and returned two incorrect amounts on answerable requests. No arm accepted a missing-row trap. The frozen B0 prompt specifies row and column only. Its errors therefore measure the whole direct approach, including the scope information omitted by that prompt.

## First failed checks

Each review contributes one reason from the existing decision function. The counts describe where evaluation stopped. Later checks may also have failed.

| First reason | Frozen S | Candidate B | Improved OCR |
|---|---:|---:|---:|
| `NOTICE_NOT_CONFIRMED` | 0 | 90 | 90 |
| `NO_CANDIDATE` | 7 | 0 | 0 |
| `READER_FAULT` | 5 | 0 | 0 |
| `TABLE_NOT_UNIQUE` | 57 | 0 | 0 |
| `UNIT_OR_SCOPE` | 16 | 0 | 0 |
| `VALUE_CONFLICT` | 1 | 0 | 0 |
| `WRONG_ROLE` | 1 | 0 | 0 |
| **Total reviews** | **87** | **90** | **90** |

Frozen S could not identify a unique table in 57 reviews. Its five `READER_FAULT` reviews correspond to the five B1 `PARSE_FAULT` records. Candidate B and Improved OCR both stopped before matching the row or checking the amount. `NOTICE_NOT_CONFIRMED` means no cell passed the notice scope check. The code alone cannot distinguish an empty set of detected cells from a failed scope match.

## Provenance and limitations

- Lock, scorer and private replay HEAD were all `d1bbd83e62b625f0fc5d20dc6984f242328a3f39`. The inference worker used `freeze-v1-r2` and Patram1.5-7B revision `02bef1fe7f87ee19288aacca852a7314567e3d96`.
- `input_sha256` = `cd920a05d67567fbeccae0560e48d935cce849cec38b947d83941de02267678b`
- `verified_against_prerun_lock: true`
- Kaggle output ZIP SHA-256 = `0d795aac2f754f3c5ea3ae366fe189bd24a5e07069c4e4a3e8817273f3c620d1`
- Dual Tesla T4, FP16, deterministic decoding. Total call time was 26m 43s for 180 calls (90 B0 and 90 B1), including 5 B1 parse faults. All 90 requests remained in the denominator.
- Private CPU replay reproduced both [results JSON](fresh_holdout_results.json) and [summary CSV](fresh_holdout_summary.csv) byte for byte. No additional inference was run.
- The [pre-run lock](fresh_holdout_prerun_lock.json) covers 30 pages from ten institutions with zero overlap against the 14 prior institutions. Six requests lacked an academic year.
- Labels for `fresh-04`, `fresh-05` and `fresh-06` carry `AI-audit-pending-human`. Their audit remains provisional. Predictions have now been viewed, so later checks cannot establish pre-run human signoff. Two of Frozen S's three correct accepts fall in this provisional subset.
