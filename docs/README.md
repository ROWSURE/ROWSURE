# RowSure results and evidence

[Two-page write-up](../WRITEUP.pdf) · [Reproduction guide](reproduction.md) · [Claims ledger](../release/claims/06_CLAIMS.csv) · [Freeze manifest](../freeze.json)

**Frozen S is the shipped verifier.** It checks Patram’s proposed amount against independent OCR at one printed address. The tables below separate development, synthetic evaluation, post-freeze tests and diagnostics. Results from different samples should not be pooled.

## Frozen S outcomes

Accuracy is the fraction of accepted answers that were correct. Coverage counts correct and incorrect accepts together. A review asks a person to check the evidence. An abstention reports confirmed absence.

| Evaluation | Requests | Right | Wrong | Review | Abstain | Correct among accepts |
|---|---:|---:|---:|---:|---:|---:|
| [Pilot, fictional development](../REPORT.md) | 48 | 35 | 0 | 13 | 0 | 35/35 |
| [Institutional calibration](../REPORT.md) | 87 | 8 | 0 | 79 | 0 | 8/8 |
| [Phase 4, self-sealed synthetic](../release/phase4/README.md) | 120 | 95 | 0 | 20 | 5 | 95/95 |
| [FinTabNetQA](../release/post_freeze/fintabnetqa/README.md) | 40 | 2 | 1 | 37 | 0 | 2/3 |
| [Sprint B, unseen institutions](../release/post_freeze/fresh_holdout_report.md) | 90 | 3 | 0 | 87 | 0 | 3/3 |
| [Five-prompt study, current JSON replay](../release/post_freeze/prompt_study/README.md) | 72 | 48 | 0 | 24 | 0 | 48/48 |

## How to interpret the results

- **Development.** [Early OCR and GPU tests](phase1.md) measured feasibility. The [initial pilot](phase2.md) released no answers through S. After changes to OCR matching, verification and structured response recovery, the [corrected replay](../REPORT.md) used the same saved Patram reads. Calibration labels had a single audited pass with human signoff pending.
- **Synthetic evaluation.** All five disputed cropped amounts were legible. The team withdrew the apparent five-error gain against B1. OCR alone released the same 95 pages. The [repeat run](../release/post_freeze/phase4-rerun/README.md) matched 240 response texts and 960 decisions on previously opened pages.
- **Financial tables.** The [pre-run rule](../release/post_freeze/fintabnetqa/prerun.md) requires the printed currency. S released 720,894 in place of $720,894.
- **Fresh notices.** Sprint B scored normalized INR amounts without checking coordinates. All 30 traps went to review. Only two institutions contributed accepts. Three institutions’ labels remain provisional. See the [pre-run lock](../release/post_freeze/fresh_holdout_prerun_lock.json), [aggregate JSON](../release/post_freeze/fresh_holdout_results.json) and [scorecard CSV](../release/post_freeze/fresh_holdout_summary.csv).
- **Prompt study.** On fictional pages, current JSON recovery and injected Ideal B1 produced the same 48 correct releases. Deterministic HTML lookup yielded 12 correct releases through S. The [aggregate study](../release/post_freeze/prompt_study/summary.json) separates historical inference from the injected diagnostic.

## Additional experiments

| Question | Finding |
|---|---|
| [Can a matching cell belong to the wrong notice?](../release/post_freeze/notice_check/README.md) | Yes. Injected examples exposed group and year mismatches in Frozen S. |
| [Did Candidate B generalize?](../release/post_freeze/candidate_dev/README.md) | It answered 10/87 calibration requests but released 0/90 on Sprint B. It was not promoted. |
| [Why did the notice check stop every request?](../release/post_freeze/notice_ablation.md) | The post-hoc analysis separates missing cells from scope mismatches and tests the effect of bypassing one check. |
| [How reliable are confidence signals?](../release/post_freeze/trust_signals/README.md) | Agreement and token scores missed some wrong releases on development data. |
| [Can users ask in English, Hindi and Hinglish?](../release/post_freeze/multilingual/README.md) | The parser matched 60 phrasings across 20 development groups. This tested questions, without evaluating Hindi document OCR. |
| [What happens under injected faults?](../release/phase4/injected-faults.json) | S reviewed digit, row, column and unit changes. Dropping a non-target column preserved the 40 correct releases. These were simulated faults. |

[Main project](../README.md) · [Kaggle access](kaggle.md) · [Submission packaging](../submission/README.md)
