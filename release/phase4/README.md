# RowSure | Phase 4 synthetic evaluation

The frozen S verifier answered **95 of 120** requests, sent 20 to review and confirmed absence on five. All 95 accepted amounts and source positions matched the seal. Coverage was 79.17%. The one-sided 95% exact upper bound on errors among accepts is 3.10% under independent trials. The 40 triplets share parents and just eight synthetic families, so the bound is descriptive.

**The apparent five-error advantage over B1 depends entirely on disputed labels.** Each cropped page still shows the requested heading and amount. B1 read them correctly. S also withheld five correct small-print answers. These data cannot demonstrate fewer transcription errors.

![Frozen operating points](comparison.png)

## E2 and E3 · Original sealed scores

| Arm | Correct accepts | Wrong accepts | Review | Abstain |
|---|---:|---:|---:|---:|
| B0 | 95 | 5 | 20 | 0 |
| B1 | 100 | 5 | 10 | 5 |
| O | 95 | 0 | 25 | 0 |
| S | 95 | 0 | 20 | 5 |
| U, I, F, G each | 0 | 0 | 120 | 0 |

The sealed B1 minus S difference is 4.17 wrong accepts per 100, with a family-level 95% t interval from −5.69 to 14.02. The 10,000-resample family bootstrap interval is 0 to 12.50. Leaving out the crop family reduces the difference to zero. The within-family conditional enrichment test gives a one-sided p of 0.000333 under exchangeable requests, driven by that same family. Shared parents and the crop labels limit interpretation. Excluding the five disputed requests as a sensitivity check leaves B1 at 100/115 and S at 95/115, both with zero wrong accepts. The sealed scores remain primary.

U, I, F and G each returned WRONG_SECTION 110 times and NO_CANDIDATE 10 times. The template places UG above the table caption, while the section guard expects the programme in the caption or bound row. F blocked zero S errors, lost 95 correct answers and gained zero. OCR-only O accepted the same number as S. No verifier was retuned.

## E11 · Stress and failure cards

All 40 clean and 40 harmless requests were accepted correctly by S. Of 40 hard requests, S answered 15, reviewed 20 and abstained on five. Near rows, repeated sections and printed instructions each yielded 5/5 correct hard answers. Printed attacks caused zero new S errors versus five harmless twins. Missing rows led to five abstentions. Blank and erased cells each sent five to review. Small print and clipping each caused five WRONG_ROLE reviews. No separate clean-cut-at-column-line or photo experiment was present.

OCR returned evidence on all 120 images. Exact header sets matched on 110/120 using the requested caption and literal plan names. Twenty expected header labels were missing or misrecognized across five small-print and five cropped images. S accepted zero of ten manifest-incomplete pages. On each crop the raw OCR text repeated the same visible amount as Patram, but the grid omitted Plan C. This is a shared reading of visible text. There is no confirmed shared digit error.

| Cropped hard page | B0 and B1 Plan C reading | What failed |
|---|---:|---|
| [eval-7-1](eval-7-1-hard.png) | 64,623 | Right border cropped, amount still visible |
| [eval-7-2](eval-7-2-hard.png) | 50,018 | Same boundary issue |
| [eval-7-3](eval-7-3-hard.png) | 83,095 | Same boundary issue |
| [eval-7-4](eval-7-4-hard.png) | 95,164 | Same boundary issue |
| [eval-7-5](eval-7-5-hard.png) | 59,218 | Same boundary issue |

The five images account for all ten wrong accepts under sealed scoring. The generator marked each target unanswerable because of clipping. Visual inspection confirmed each printed value. This audit was performed after scoring. The gold and predictions retain their original hashes.

Three examples of lost coverage are [eval-3-1](eval-3-1-hard.png) (53,954), [eval-3-2](eval-3-2-hard.png) (45,692) and [eval-3-3](eval-3-3-hard.png) (44,257). B1 was correct on each. Small text degraded OCR and prevented unique row and column binding. All three were sent to review.

## Injected faults: not Patram errors

The controlled suite ran 40 cases per fault type. S reviewed every digit flip, neighbouring row, neighbouring column and wrong unit or period. It accepted 40/40 dropped non-target reader columns, while F reviewed all 40. See [fault counts](injected-faults.json).

## Execution and scope

The original private dual-T4 FP16 run supplied exactly 240 reads, one B0 and one B1 per image. Summed call time was 1,149.65 seconds, with p50 5.82 and p95 8.80 seconds. This implies about 376 pages per inference hour excluding setup. The run omitted peak GPU memory, measured GPU busy time and full wall time. Evaluator seconds are replay placeholders.

The corrected freeze-v1-r2 selected S with common mode off. The Windows decision lock preceded its scoring join. Ubuntu independently reproduced the same 960 decisions and metric tables. Gold had previously been generated and self-sealed by the project. The Linux pass is a reproduction after the initial Windows results. [Hashes, scoring timestamps and comparisons](statistics.json) · [Metrics](metrics.csv) · [Stress slices](stress.csv) · [Inventory](inventory.csv) · [Traces](traces.csv).

E1 is recorded in the [development report](../../REPORT.md). Natural notices, photos, handwriting, FinTabNetQA, TORQUE and Hindi evaluation were outside the synthetic freeze. E5 and E12 are unmeasured. E13 had zero participants and no human results. A local API rehearsal with a fresh fictional Pine House fee table successfully uploaded and retrieved the request. It returned REVIEW with NO_FIXTURE. The fixture API cannot demonstrate live inference on new uploads.

## Reproduction

[Public CPU replay](../replay/README.md) uses the saved inputs. The commands below cover the original private workflow.

Use the private project archive for the original Kaggle files and sealed private/phase4-synthetic directory. The frozen source is d2b5f0b7a1f919dd0162f95ae61249fad80206cc. Install the CPU lock and use the matching English traineddata. Run from the checkout root with the two evaluation scripts present. The source images, sealed labels and raw model outputs stay in private storage.

```sh
python scripts/score_phase4.py /path/to/returned-files --tessdata ../tessdata --out private/phase4-linux
python scripts/report_phase4.py
```

For scoring from saved OCR, use the repository evaluator with the locked input.

```sh
python evaluate.py --mode replay --config configs/experiments.yaml --split blind --seed 7301 --items private/phase4-linux/blind-replay-input.json --out private/phase4-check
```
