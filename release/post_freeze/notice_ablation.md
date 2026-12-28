# Sprint B notice check | Post-hoc diagnostic

This CPU diagnostic uses the [locked input](fresh_holdout_prerun_lock.json) and saved Kaggle return identified in the [holdout report](fresh_holdout_report.md). The original decisions matched the [published results](fresh_holdout_results.json) across all seven arms before comparison. The diagnostic requires private inputs. No new inference, prompt change or retuning took place.

## Why the notice check stopped

Both Candidate B and Improved OCR returned `NOTICE_NOT_CONFIRMED` on all 90 requests. Counts below describe requests, including repeats on the same page. They do not establish which words were actually absent from the printed page.

| Diagnostic category | Requests |
|---|---:|
| No cell detected by the layout pass | 21 |
| Compound scope mismatch involving a notice identifier | 37 |
| Period and currency alone both failed | 13 |
| Exactly one component failed | 17 |
| Other scope restrictions | 2 |

For a nonempty layout, compare each cell's local scope with the request using six component tests from [the candidate verifier](../../post_freeze/candidate/verifier_v2.py). In order, test normalized title containment, programme match, period match, currency evidence after removing the yen symbol, requested group inclusion and requested year inclusion. Select the fewest failed components for diagnosis only, breaking ties lexicographically by the tuple of failed names in that order (`title`, `programme`, `basis`, `currency`, `group`, `year`). Compound scope means at least two failed components including title, programme, group or year. The full verifier also checks conflicts and other restrictions. These six components alone cannot authorize a release.

## Removing only the notice filter

In a separate in-memory pass through the [scorer](../../post_freeze/fresh_holdout/score_fresh_holdout.py), reuse each saved B1 read and layout. For the diagnostic call to `verify` only, let every detected cell pass `scope`. Leave the row, column, geometry, printed amount and reader checks intact. An empty layout still has no eligible cells.

| Arm with notice filter bypassed | Accepted on answerable requests | Wrong-group accepts | Reviews |
|---|---:|---:|---:|
| Improved OCR | 7 | 2 | 81 |
| Candidate B | 4 | 0 | 86 |

The Patram-based checks held both wrong-group proposals, one for `TITLE` and one for `UNIT`. They also held three answerable proposals. This paired comparison describes only the bypass experiment. With screening enabled, neither arm accepted anything. Frozen S remains the shipped reference.
