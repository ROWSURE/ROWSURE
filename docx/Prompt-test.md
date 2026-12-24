# B1 prompt test

**Why.** In the Phase 2 pilot, S, U, I and F released nothing. Most structured replies held one cell, and the checks need the whole row. Run this before calibration.

## What it compares

| Prompt | Arm | Change |
|---|---|---|
| `direct` | B0 | Current direct question |
| `direct_title` | B0 | Adds the table title |
| `block_json` | B1 | Current JSON prompt, the control |
| `block_table_candidate` | B1 | Clearer JSON prompt from the Phase 2 review |
| `block_html` | B1 | BharatGen's table prompt. Our code finds the cell |

There are 24 new fictional pages with three requests each. 56 of the 72 requests have an answer. The others ask for a missing row, a blank cell, or one amount where the columns differ. Six pages use merged headings, which our layout checks do not support, so no verified arm can release there.

These pages are for development. The answers come from the generator, with no human labels. Never add them to calibration or blind data.

## Run it on Kaggle

1. Create a **private** dataset from `RowSure-Prompt-Test-Dataset.zip`. It holds pages, requests and code, but no answers. Do not upload the `key` folder.
2. Import `kaggle/prompt_test.ipynb` as a **private** notebook. Attach only that dataset. Select **GPU T4 x2**, turn internet on and enable the `HF_TOKEN` secret.
3. Choose **Save Version → Save & Run All**. The log first shows one reply from every prompt. Stop the run if they all look broken.
4. Download `RowSure-Prompt-Results.zip` and save it in `private/`.

There are 300 model calls. OCR runs last, so an OCR problem cannot lose the replies.

## Score it

~~~sh
python scripts/prompt_test.py score
~~~

The prompt rule is section 7 of the build plan, fixed before any result. Another prompt replaces `block_json` with at least 3 more correct answers, or within 1 with fewer faults. HTML is dropped if it takes over 1.5 times as long, or if more than 5 in 48 replies hit the output limit.

Then read the arm table. `perfect` is the most each arm can release with these pages and this OCR. If the chosen prompt still releases almost nothing, fix that before calibration.

The rule counts correct amounts only. It ignores wrong answers and incomplete rows, so it could keep a prompt that the checked arms cannot use. The scorer prints a `CHECK` line when that happens. The team then decides, and records why.

## Limits

- HTML has no programme, period or currency. The code takes them from the request, and OCR must still find them on the page.
- The `block_keys` prompt from the plan is not included. Its reply format is not defined well enough to parse.
- Clean, printed English pages only. This says nothing about scans, photos or Hindi.
