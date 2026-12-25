# Phase 3 closeout under the revised hackathon workflow

The reported system uses dual Tesla T4 FP16 with Patram revision `02bef1fe7f87ee19288aacca852a7314567e3d96`. The recorded Kaggle runtime is Python 3.13.16, PyTorch 2.11.0+cu130 and CUDA 13.0. BF16 parity was dropped by the project owner. The attempted Modal execution made no BF16 model calls.

## Annotation and recovery

Calibration uses a single audited verification pass. It has no independent two-reader agreement claim. `single_verified` is an explicit gold provenance value. The original supplied label files and raw Kaggle outputs remain private and unchanged.

The retained calibration split has 29 pages and 87 requests. NIT Durgapur (`cal-24`) and its three requests are excluded. The remaining 13 institutions and their template families are reserved for calibration. The source ledger records the project owner's approval for private, non-commercial hackathon evaluation of publicly published fee notices, with redistribution restricted.

The final request metadata corrects the fellowship column on cal-09 and supplies the requested campus fee fields on cal-10 through cal-12. Electricity on cal-29 and cal-30 is a literal generic lookup, with no inferred semester period. The two pages retain their failed OCR layout evidence. All local OCR was rerun on the exact retained images before replay.

Physical source indices start at one after the final column header and exclude the stacked column header rows. Body section separators below those headers retain physical positions. The IIT Bombay labels on cal-05 and cal-06 were offset by one body separator and were corrected with a private before-and-after audit. Merged or unsupported layouts still route through the ordinary verification checks.

All 48 pilot semantic records were recovered from seed 7301 and checked against the saved generator records and key. Exact images came from the original worker ZIP and match the saved 96 Patram reads. The alternate local renders have different byte hashes. The recovered gold uses `generator_plus_key`. A newly recorded recovery lock preserves the old inference seal as provenance and states that the original independent annotation lock was unavailable. No new Phase 2 GPU inference was performed.

## E1 result

E1 used 48 pilot plus 87 calibration requests, a total of 135. Every original B0 and B1 pair was retained, including 11 B1 parse faults. Both common mode settings were scored before the freeze.

| Arm | Common mode | Correct accepts | Wrong accepts | Review | Abstain | Score per 100 |
|---|---|---:|---:|---:|---:|---:|
| S | off | 0 | 0 | 135 | 0 | 0 |
| U | off | 0 | 0 | 135 | 0 | 0 |
| I | off | 0 | 0 | 135 | 0 | 0 |
| F | off | 0 | 0 | 135 | 0 | 0 |
| S | on | 0 | 0 | 135 | 0 | 0 |
| U | on | 0 | 0 | 135 | 0 | 0 |
| I | on | 0 | 0 | 135 | 0 | 0 |
| F | on | 0 | 0 | 135 | 0 | 0 |

The fixed score is correct accepts minus five times wrong accepts per 100 requests, with penalty ten as a sensitivity check. The simplest-arm tie rule selects S. With both common settings tied, common mode is disabled. This is a fallback configuration with zero demonstrated answer coverage. No improvement in accepted-answer performance is established.

The controls accepted 101 B0 answers (95 correct, six wrong), 17 B1 answers (15 correct, two wrong), and 15 OCR-only answers (all correct under the recovered labels). S/U/I/F withheld every case. The S review reasons were TABLE_NOT_UNIQUE (77), COUNT_MISMATCH (15), HEADER_PATH (15), READER_FAULT (11), WITNESS_FAULT (six), DUPLICATE_HEADING (four), INK_OUTSIDE (four), and WRONG_ROLE (three).

## Freeze and Phase 4 coverage

The freeze records S, `allow_common=false`, the reported FP16 runtime, the actual synthetic holdout gold seal, the task manifests, annotation limitations, policy hash and the dropped BF16 check. The researcher generated and self-sealed 120 new synthetic holdout images across 40 parent triplets and eight families before any Phase 4 model predictions. These have generator-derived labels and no independent readability audit. Gold and answer keys remain separate from the Kaggle worker inputs.

There are no local unseen natural notice, real photograph, handwriting, or screened public benchmark gold sets. The packaged Phase 4 worker covers the synthetic holdout only. The original plan's natural, photo, handwriting and benchmark counts are unmet. Adding those strata requires new set manifests and seals before their inference, and an explicitly versioned freeze update. They must not be silently included under this synthetic-only seal.

Reproduce the input recovery and E1 with `python scripts/phase3_closeout.py --workspace D:/ROWSURE`. The private report bundles, raw hashes, label audit and selection are in `private/phase3-final/` within the phase3 checkout. Generate the separate holdout with `python generator/phase4_stress.py --arm S`. The source seed is 7301; the generator's separate evaluation namespace prevents pilot ID reuse.
