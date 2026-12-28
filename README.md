# RowSure

**Two readers, one address, or a person decides.**

RowSure checks numeric answers in printed fee tables. BharatGen’s Patram proposes an amount. Independent OCR locates the printed row and column. The shipped verifier, **Frozen S**, returns the amount and its source only when the evidence agrees.

[Try the demo](https://rowsure.github.io/ROWSURE/) · [Two-page write-up](WRITEUP.pdf) · [Results and methods](docs/README.md) · [Judge notebook](kaggle/judge_demo.ipynb) · [Reproduce](docs/reproduction.md)

![Patram gives the Seat rental amount for a missing Seat rent row. RowSure sends the request to review.](release/figures/V1_hero.png)

## Try a lookup

In the demo, select **Accepted** to see the UG residence charge for Plan C. The page shows ₹57,916 per semester at table 1, row 4, column 3. Choose **Try to fool it** and change one digit. The verifier sends the disagreement to **REVIEW**. Select **Confirmed absent** to see **ABSTAIN** on a page where both readers confirm the requested row is missing.

The browser uses saved examples. For a fresh Patram run, open the [Kaggle notebook](kaggle/judge_demo.ipynb). For a CPU replay, use Python 3.12 in a virtual environment and run

```sh
python -m pip install -r requirements-cpu.lock
python -B scripts/reproduce.py --all
```

The replay checks 960 status and value pairs against saved Phase 4 traces. A match measures repeatability. See the [reproduction guide](docs/reproduction.md) for additional splits and tests.

## Results

Each cell shows **right / wrong / review / abstain**. B0 asks Patram directly. B1 reads a structured response. Ask twice requires matching answers from both. S is the frozen RowSure verifier.

| Evidence | Requests | B0 | B1 | Ask twice | RowSure S |
|---|---:|---|---|---|---|
| Pilot · synthetic development | 48 | 29 / 4 / 15 / 0 | 38 / 5 / 5 / 0 | 28 / 2 / 18 / 0 | 35 / 0 / 13 / 0 |
| Real notices · development | 87 | 66 / 2 / 19 / 0 | 48 / 0 / 34 / 5 | 46 / 0 / 41 / 0 | 8 / 0 / 79 / 0 |
| Phase 4 · synthetic | 120 | 95 / 5 / 20 / 0 | 100 / 5 / 10 / 5 | 95 / 5 / 20 / 0 | 95 / 0 / 20 / 5 |
| FinTabNetQA · post-freeze | 40 | 4 / 0 / 36 / 0 | 27 / 7 / 6 / 0 | 3 / 0 / 37 / 0 | 2 / 1 / 37 / 0 |

**REVIEW is normal on real notices.** RowSure answered 8/87. On FinTabNetQA it released three answers and missed the currency symbol on one. The OCR-only arm releases zero on question-only inputs without a row label. [Benchmark protocol and results](release/post_freeze/fintabnetqa/README.md)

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

## Post-freeze studies

- [Five-prompt study](release/post_freeze/prompt_study/README.md). On 72 fictional requests, Frozen S with current JSON recovery and the injected Ideal B1 control released the same 48 correct answers and zero wrong answers. The injected control is separate from model inference.
- [Notice checks](release/post_freeze/notice_ablation.md). The post-hoc analysis explains why Candidate B reviewed every fresh request. The shipped policy remains unchanged.
- [Multilingual questions](release/post_freeze/multilingual/README.md). English, Hindi and Hinglish parsing matched 60/60 phrasings in 20 development groups. Hindi document OCR remains untested.

## What the evidence supports

- **Wrong notice (L1).** A unique cell can match the requested labels and amount even when the page prints a different group or year. Two fictional code tests reproduced this with injected reader records and local OCR. [RowSure+N, post-freeze candidate](release/post_freeze/notice_check/README.md) held both. It can still miss a mismatch when both titles appear on one page.
- **Withdrawn crop gain.** The five `eval-7-*-hard` pages retain readable amounts despite the missing border. We dispute the sealed labels and withdraw the apparent five-error advantage. S also held five correct small-print answers. OCR alone released the same 95 pages. [Phase 4 audit](release/phase4/README.md)
- **Development history.** Our first pilot replay released 0 of 48. We then repaired the OCR matching, the verifier rules and the step that recovers Patram's answer from its own cells, and replayed the same saved Patram readings. The frozen version released 35 of 48, none wrong. The pilot is therefore development evidence only.
- **Scope.** The supported target is English ruled fee tables. Real notices received a single audited pass with human signoff pending. The synthetic evaluation was self-sealed. Route prose, handwriting and math-heavy pages to review. Photographs and Hindi documents remain untested. The fixture API routes unfamiliar uploads to review.

## Versions and attribution

The [freeze manifest](freeze.json) pins Patram 1.5-7B, dual Tesla T4 FP16 only, S and common mode off. BF16 parity was dropped. The benchmark, reproduction, trust analysis and optional notice veto were added after freezing. The default suite passed 226 tests. The candidate, multilingual and prompt-study suites passed another 52, for 278 in total. [Claims ledger](release/claims/06_CLAIMS.csv) · [Development report](REPORT.md) · [Architecture](release/figures/flow_architecture.png)

Code is distributed under [Apache 2.0](LICENSE). Benchmark attribution and CC BY 4.0 terms appear in the [pre-run record](release/post_freeze/fintabnetqa/prerun.md). Model access is subject to its own terms. Institutional and benchmark images stay private.

AI tools assisted with implementation, label review, tests, analysis, figures and writing. Patram generated the model readings. The two notice-limit examples use simulated readings.
