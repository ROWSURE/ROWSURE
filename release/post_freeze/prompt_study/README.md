# Five-prompt study on fictional fee tables

Include the study as exploratory evidence only. Retain Frozen S with block_json and allow_common=false. Defer prompt replacement and Candidate B promotion. Evaluate direct_title separately on unseen pages before deployment.

This is a post-freeze development comparison on 24 generated pages and 72 requests. The generator supplied the labels. There were 56 answerable requests, 16 unanswerable requests, 64 printed rows and 8 missing rows. The 12 common-mode requests remain in the denominator with common releases disabled on verified arms. These pages provide no fresh institutional evidence.

## Provenance

Historical worker eaa13c6e62150deed115911de9bbc6c36b2c30d2. Current verifier base 62c525c2cbaea1ec5054d0226261a57e3497a140.
Dataset SHA-256 `3db35223dc91b4d7534ab27a1d28734b17158776e3415391218117aaaa7b716f`. Results SHA-256 `b6dc1d2ae43cf251dcc467092c2ccd6ead76525bcd2c17179ca4f72fb204a6ca`.
Model bharatgenai/Patram1.5-7B at 02bef1fe7f87ee19288aacca852a7314567e3d96, dual Tesla T4 FP16. All 312 calls came from the saved run. No new inference.

## Historical score and time

Right and wrong count unverified primary amounts. Full requires the ordered row among 64 printed rows. Absent counts native absence on the eight missing rows. The last column gives generation latency per unique call.

| Prompt | Right | Wrong | Full | Absent | Faults | Capped records | Calls | Total s | p50 / p95 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| direct | 48 | 8 | 0 | 0 | 0 | 0 | 72 | 275.6 | 3.458 / 6.83 |
| direct_title | 56 | 5 | 0 | 0 | 0 | 0 | 72 | 259.5 | 3.352 / 5.768 |
| block_json | 2 | 1 | 26 | 0 | 0 | 0 | 72 | 775.5 | 10.017 / 15.125 |
| block_table_candidate | 56 | 12 | 8 | 0 | 0 | 0 | 72 | 952.4 | 12.862 / 15.406 |
| block_html | 14 | 0 | 16 | 2 | 0 | 0 | 24 | 1546.8 | 70.27 / 87.209 |

HTML used one transcription per page, shared by three requests. Of 72 records, 48 reused a page call. Mean time was 64.449 s/page and 21.483 s/request. Amortized request p50/p95 were 23.423/29.144 s. 0 pages and 0 request records hit the cap. These times exclude deterministic lookup and verification. The archive does not establish cold-cache wall time.

HTML was parsed as inert text. Lookup expands bounded spans, requires a unique matching table, row and column, and permits a single untitled table under the historical rule. Ambiguity cannot select the first amount. Request-supplied context needs independent page evidence for verification. All 72 HTML decisions reproduced the saved parse. 0 lacked independent page scope.

Section 7 selected **block_table_candidate** by raw amount count. HTML exceeded 1.5 times JSON generation time. The historical selector does not optimize verified releases.

- CHECK: block_table_candidate gives more wrong answers than block_json, block_html.
- CHECK: The checked arms do better with block_html than with block_table_candidate. The team should decide before calibration.

Historical verified outcomes are right / wrong / review / abstain. The perfect row is injected.

| Historical B1 | O | S | U | I | F |
|---|---|---|---|---|---|
| block_html | 35/0/37/0 | 12/0/59/1 | 10/0/61/1 | 10/0/61/1 | 12/0/59/1 |
| block_json | 35/0/37/0 | 1/0/71/0 | 1/0/71/0 | 1/0/71/0 | 1/0/71/0 |
| block_table_candidate | 35/0/37/0 | 0/0/72/0 | 0/0/72/0 | 0/0/72/0 | 0/0/72/0 |
| perfect | 35/0/37/0 | 35/0/32/5 | 30/0/37/5 | 30/0/37/5 | 35/0/32/5 |

## Current replay

The current parser reproduced the saved structured fields before primary recovery on all 216 B1 records. Current recovery changed 56 JSON primary fields. This explains why historical and current raw B1 scores differ. All 24 pinned English OCR word sets were held fixed. Current layout detection changed table records on 9 pages and cell records on 8. Cross-version changes cannot be attributed to prompting alone.

Counts are right / wrong / review / abstain. B0, B1 and Ask twice use amount-only scoring. Frozen S, Candidate B and OCR2 require a correct amount and exact source set. An accepted unanswerable request is wrong. Accuracy with no accepts is undefined. A second control pass matched all decisions. OCR2 was invariant.

| B0 + B1 | B0 | B1 | Ask twice | Frozen S | Candidate B | OCR2 |
|---|---|---|---|---|---|---|
| direct + block_json | 48/8/14/2 | 56/3/11/2 | 48/3/21/0 | 48/0/24/0 | 12/0/60/0 | 12/0/60/0 |
| direct + block_table_candidate | 48/8/14/2 | 56/12/4/0 | 48/5/19/0 | 2/0/70/0 | 12/0/60/0 | 12/0/60/0 |
| direct + block_html | 48/8/14/2 | 14/0/56/2 | 6/0/66/0 | 12/0/58/2 | 12/0/60/0 | 12/0/60/0 |
| direct_title + block_json | 56/5/9/2 | 56/3/11/2 | 56/1/15/0 | 48/0/24/0 | 12/0/60/0 | 12/0/60/0 |

Only the B0 prompt changes in the title comparison. Verified decisions were unchanged. The revised B0 reduced errors but still released wrong answers.

## Ideal B1 diagnostic (injected)

After all real variants completed, generator rows supplied a separate structured B1. The diagnostic holds B0, OCR, geometry and policy fixed. It estimates remaining verifier limits under these inputs. It is excluded from model counts and is not a universal upper bound.

- B1 with Ideal B1: 56/0/8/8.
- S with Ideal B1: 48/0/18/6.
- B with Ideal B1: 12/0/60/0.
- OCR2 with Ideal B1: 12/0/60/0.
- ask_twice with Ideal B1: 48/0/24/0.

Frozen S released 48 correct answers with current JSON and 48 with Ideal B1 (0 gained, 0 lost). The remaining answerable reviews break down as 6 UNIQUE_ONLY, 2 COUNT_MISMATCH. Inspect layout and policy failures before spending more inference budget. Candidate B and OCR2 released the same correct answers across all variants. The model veto prevented no additional errors here.

## Paired changes and first review reasons

Each comparison uses direct + block_json as the starting point. Gains and losses count correct releases. Errors added and prevented count changed wrong releases. The injected row stays separate from real inference.

| Variant | Arm | Gains / losses | Errors added / prevented | Trap errors | Source correct / checked | First review reasons |
|---|---|---|---|---:|---|---|
| block_json | B0 | 0 / 0 | 0 / 0 | 6 | - | NO_CANDIDATE 14 |
| block_json | B1 | 0 / 0 | 0 / 0 | 3 | - | NO_CANDIDATE 11 |
| block_json | ask_twice | 0 / 0 | 0 / 0 | 3 | - | DISAGREE 21 |
| block_json | S | 0 / 0 | 0 / 0 | 0 | 48/48 | ABSENCE_NOT_ESTABLISHED 2, COUNT_MISMATCH 2, NO_CANDIDATE 11, UNIQUE_ONLY 6, WRONG_ROLE 3 |
| block_json | B | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| block_json | OCR2 | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| block_table_candidate | B0 | 0 / 0 | 0 / 0 | 6 | - | NO_CANDIDATE 14 |
| block_table_candidate | B1 | 0 / 0 | 9 / 0 | 12 | - | NO_CANDIDATE 4 |
| block_table_candidate | ask_twice | 0 / 0 | 3 / 1 | 5 | - | DISAGREE 19 |
| block_table_candidate | S | 0 / 46 | 0 / 0 | 0 | 2/2 | COUNT_MISMATCH 3, HEADER_PATH 42, NO_CANDIDATE 4, UNIT_OR_SCOPE 11, WRONG_ROLE 10 |
| block_table_candidate | B | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| block_table_candidate | OCR2 | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| block_html | B0 | 0 / 0 | 0 / 0 | 6 | - | NO_CANDIDATE 14 |
| block_html | B1 | 0 / 42 | 0 / 3 | 0 | - | NO_CANDIDATE 56 |
| block_html | ask_twice | 0 / 42 | 0 / 3 | 0 | - | DISAGREE 66 |
| block_html | S | 0 / 36 | 0 / 0 | 0 | 12/12 | UNCLEAR 56, UNIQUE_ONLY 2 |
| block_html | B | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| block_html | OCR2 | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| direct_title | B0 | 8 / 0 | 1 / 4 | 5 | - | NO_CANDIDATE 9 |
| direct_title | B1 | 0 / 0 | 0 / 0 | 3 | - | NO_CANDIDATE 11 |
| direct_title | ask_twice | 8 / 0 | 0 / 2 | 1 | - | DISAGREE 15 |
| direct_title | S | 0 / 0 | 0 / 0 | 0 | 48/48 | ABSENCE_NOT_ESTABLISHED 2, COUNT_MISMATCH 2, NO_CANDIDATE 11, UNIQUE_ONLY 6, WRONG_ROLE 3 |
| direct_title | B | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| direct_title | OCR2 | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| ideal_b1 (injected) | B0 | 0 / 0 | 0 / 0 | 6 | - | NO_CANDIDATE 14 |
| ideal_b1 (injected) | B1 | 0 / 0 | 0 / 3 | 0 | - | NO_CANDIDATE 8 |
| ideal_b1 (injected) | ask_twice | 0 / 0 | 0 / 3 | 0 | - | DISAGREE 24 |
| ideal_b1 (injected) | S | 0 / 0 | 0 / 0 | 0 | 48/48 | COUNT_MISMATCH 4, UNCLEAR 8, UNIQUE_ONLY 6 |
| ideal_b1 (injected) | B | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |
| ideal_b1 (injected) | OCR2 | 0 / 0 | 0 / 0 | 0 | 12/12 | DISABLED 12, GEOMETRY 1, NOTICE_NOT_CONFIRMED 45, NO_UNIQUE_PATH 2 |

[Aggregate data](summary.json) includes historical layout slices, timings, source checks, OCR2-to-B comparisons and paired gaps to Ideal B1.
