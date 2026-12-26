# RowSure Phase 3 closeout

The corrected freeze-v1 release is tagged `freeze-v1-r2`. The original published tag records the earlier zero-coverage run. The shipped verifier is **S**, with `allow_common=false`. It accepted 43 of 135 development requests. All 43 matched the printed value and canonical source. Coverage on institutional notices was 8/87, so most still require review. These are development results.

## Step 5 replay

Both common settings produced the same counts. Coverage counts all accepts, including errors in the reader controls. B1 also abstained on five calibration items.

| Arm | Pilot accepts / 48 | Errors | Review | Calibration accepts / 87 | Errors | Review |
|---|---:|---:|---:|---:|---:|---:|
| B0 | 33 | 4 | 15 | 68 | 2 | 19 |
| B1 | 43 | 5 | 5 | 48 | 0 | 34 |
| O | 20 | 0 | 28 | 4 | 0 | 83 |
| S | 35 | 0 | 13 | 8 | 0 | 79 |
| U | 35 | 0 | 13 | 7 | 0 | 80 |
| I | 35 | 0 | 13 | 7 | 0 | 80 |
| F | 35 | 0 | 13 | 7 | 0 | 80 |

The repository scores correct accepts minus five times wrong accepts per 100 requests and prefers the simplest arm within two points of the best. S led with 43 correct accepts. U, I and F each had 42. Common mode was disabled on the tie.

## Post-Freeze 10-Institution Fresh Holdout (Sprint B)

**Frozen S (`freeze-v1-r2`, `allow_common=false`) remains the primary shipped reference.** It answered 3 of 90 requests correctly and sent 87 to review, including all 30 traps. The three accepts came from only two institutions. The 100% accuracy applies to those three answers alone.

| Arm | Right / wrong / review / abstain | Accuracy among accepts | Coverage | Trap errors / 30 |
|---|---|---:|---:|---:|
| B0 | 51 / 16 / 23 / 0 | 76.1% | 74.4% | 16 |
| B1 | 53 / 16 / 12 / 9 | 76.8% | 76.7% | 14 |
| Ask twice | 50 / 13 / 27 / 0 | 79.4% | 70.0% | 13 |
| Frozen O | 1 / 0 / 89 / 0 | 100.0% | 1.1% | 0 |
| Improved OCR | 0 / 0 / 90 / 0 | — | 0.0% | 0 |
| Frozen S | 3 / 0 / 87 / 0 | 100.0% | 3.3% | 0 |
| Candidate B | 0 / 0 / 90 / 0 | — | 0.0% | 0 |

Candidate B and Improved OCR each returned `NOTICE_NOT_CONFIRMED` on 90/90 requests. With no accepts, accuracy is undefined (—). Candidate B’s zero coverage is a negative generalization result. We did not promote it.

Frozen S review reasons were 57 `TABLE_NOT_UNIQUE`, 16 `UNIT_OR_SCOPE`, 7 `NO_CANDIDATE`, 5 `READER_FAULT`, 1 `WRONG_ROLE` and 1 `VALUE_CONFLICT`.

Sprint B graded normalized INR amounts on 60 answerable requests and counted any accepted trap as wrong. It did not grade source-cell coordinates. Labels for `fresh-04` through `fresh-06` remain provisional (`AI-audit-pending-human`). Predictions have been viewed, so later checks cannot establish pre-run human signoff.

[Holdout report and replay provenance](release/post_freeze/fresh_holdout_report.md) · Dual Tesla T4 FP16 · 26m 43s · 180 calls · 5 B1 parse faults · input lock `cd920a05…` · output ZIP `0d795aac…`

## Evidence and scope

The pilot uses seed 7301, generator-key recovery and the original 48 worker images. The original human lock was unavailable. Calibration covers 29 pages from 13 institutions after excluding NIT Durgapur (cal-24). Labels came from a single audited pass. The supplied records mark AI visual verification pending human signoff. Reader A and B are exports of that workflow. Use the adjudicated coordinates for scoring because the raw exports can include a serial-column offset. The licence draft records initial review status. The final ledger is configs/licences.csv.

Round 3 retained Round 2. The OCR assigned serial positions to the row labels on cal-04 and cal-23. The Day Scholar headings on cal-10 and cal-12 were truncated. The first semester header on cal-27 contained a second digit. These six requests require review.

Inference used bharatgenai/Patram1.5-7B revision 02bef1fe7f87ee19288aacca852a7314567e3d96, dual Tesla T4 FP16, Python 3.13.16, PyTorch 2.11.0+cu130 and CUDA 13.0. BF16 parity was dropped. The replay reused saved reads. Phase 4 covers only 120 self-sealed synthetic images from 40 parents across eight families. Labels are generator-derived without independent readability review. The handoff schedules 240 calls. Natural documents, photographs, handwriting and public benchmarks remain outside this holdout.

## SHA-256 checksums

- calibration_gold  `3b9c64bd8f4551117acdd9a9fb9df039fae8592afcff0fce5cd0820415c4afe7`
- pilot_gold  `115c5802ecaf52d7bf8741b472fafe604d8bb7aca5ba8c49c885f8913c381cb0`
- calibration_reads  `a73181ada5b9fed8113ad66ea07c27219de7a0f02afab89e9ef8a3b73966826f`
- pilot_reads  `b7d827ec2cb18ec6368cff6c4d0725fce1bdfeeea8ddd152de35650f6c29f2e7`
- synthetic_tasks  `c307108bea9eba59edc6286a9a1305dddc4ca0dbc1ab17038fd8bf9eb1b229a4`
- synthetic_set  `98e9cf6c1970faf01168d2bbeb3ce34390021e778b9921a67c44aedf07621e63`
- Synthetic gold seal  `9c00bb2a5cfcc23075250177a8ce232c8ea82822ccc9be9acaf79a89975f981c`

[Full replay metrics](artifacts/phase3/arm-metrics.csv) | [Review reasons](artifacts/phase3/calibration-review-reasons.csv) | [Selection scores](artifacts/phase3/selection.json) | [Freeze manifest](freeze.json)
