# Trust signals | Development diagnostics

Each row of [errors.csv](errors.csv) is one wrong release by one prompt. The pilot contributes four direct and five structured errors. Two further direct errors come from real notices. Costs count correct prompt releases across both development sets, including both prompts on the same request. Signals overlap.

| Signal | Errors flagged / 11 | Correct withheld / 181 |
|---|---:|---:|
| Same reader explicitly absent | 0 | 0 |
| Both prompts release different numbers | 4 | 0 |
| No agreement, including missing candidate | 7 | 33 |
| Minimum overlapping token probability below 0.90 | 6 | 20 |
| OCR-only releases a different value | 0 | 0 |
| No OCR confirmation, including OCR holds | 11 | 143 |
| S withholds | 11 | 106 |

Native absence cannot occur in an accepted record. The exploratory 0.90 cutoff uses the last literal occurrence of the released value, with tokens lacking offsets excluded. No released amount lacked a usable probability. These counts describe development data. They do not set the frozen policy.

[Summary](summary.json) includes per-call elapsed seconds on the original synthetic run, and ask-twice outcomes. Ask-twice requires two accepted, numerically equivalent readings under the request adapter. Count all other requests as review. The five synthetic wrong releases depend on the withdrawn crop labels.

To regenerate, run `python -B scripts/post_freeze_checks.py PATH_TO_PRIVATE_E1_BOUND_INPUTS` with the original E1 hash, English traineddata in private/tessdata and Arial available for the fictional pages.
