# RowSure Phase 2 implementation and handoff

[Coordinator checklist](Phase-2-closeout.md) / [Operator’s Kaggle instructions](Operator.md) / [Account setup and offline reading](Access-and-pilot.md) / [One-page Word report](RowSure-Phase-2.docx) / [Phase 1 foundation](../docs/phase1.md) / [Private GPU notebook template](../kaggle/phase2.ipynb)

**24 December 2026 — [Live Phase 2 results and P4 decision](Phase-2-results.md).** The exploratory batch is complete. All 96 model reads were retained. The full verifier sent all 48 requests to review. Hold automated release and both proposed extensions. We resolved the two submissions against the generated sources without a third reader. Keep these results separate from an independently adjudicated evaluation.

## Earlier CPU work and injected rehearsal

We rendered 24 fictional parent and sibling pairs with the existing generator, seed 7301, in Edge on Windows. We ran English Tesseract 5.5.4 through tesserocr 2.13.0 with the pinned English data. The Hindi data file also matched its configured hash. Hindi OCR accuracy was not measured. Use the pinned Linux environment for the official run.

| Development family | Pages | Tables | Tables with matching rule-based column count | Pages with layout warnings |
|---|---:|---:|---:|---:|
| Two categories under a merged heading | 12 | 12 | 12 | 12 |
| Six to fourteen groups under a merged heading | 12 | 12 | 12 | 12 |
| Separate PG and UG sections | 12 | 24 | 24 | 0 |
| Rent, deposit, services and total | 12 | 12 | 12 | 0 |
| **Total** | **48** | **60** | **60** | **24** |

The comparison uses the number of columns in the generator records. A column count does not identify its heading. The two merged-header families illustrate this difference. We found the correct number of vertical divisions while the heading span and the gaps between words disagreed. A review is the intended result for these unsupported layouts. Some OCR engines also return table lines as whitespace-only words. We retained raw OCR and excluded those tokens from geometry before recomputing the table checks.

The 24 flagged pages included 24 count mismatches, 24 ambiguous paths, 24 incomplete rules, 16 unexplained ink flags, 12 repeated or missing labels and two cells with multiple number tokens. These reasons overlap. All 48 pages produced text. A page without flags can still fail the row, unit, role, amount or evidence checks.

### Routing rehearsal

We passed the actual OCR results and explicitly injected transcriptions derived from the fictional generator through all eight branches. This exercise checks wiring only. It uses no Patram predictions, no locked gold and no human labels. Its output is excluded from the live scorer. Please keep the following table out of any model leaderboard.

| Branch | Accept | Review | Abstain | Operation |
|---|---:|---:|---:|---|
| B0 | 40 | 0 | 8 | Direct answer control |
| B1 | 40 | 0 | 8 | Structured answer control |
| O | 15 | 33 | 0 | OCR only, no model input |
| S | 15 | 30 | 3 | Check local heading, amount and units |
| U | 15 | 30 | 3 | Require an unambiguous path |
| I | 15 | 30 | 3 | Also require agreement on column inventory |
| F | 15 | 30 | 3 | Allow a common result with inventory |
| G | 15 | 30 | 3 | Offline common result without the inventory check |

These are 384 decisions over 48 related pages. They are neither independent trials nor evidence that the rules perform equally on real model errors. B0 and B1 reference the read itself. They have no verified physical source. O is a diagnostic. Only a supported, unchanged reader candidate can be released by a verified branch.

The original generator makes **48 specific requests and zero common requests**. That makes common-mode benefit unmeasurable on this batch. We kept its questions intact. A separate eight-case fixture check shows how the rules differ. F accepts equal, supported amounts. It holds a dissenting value, unreadable value, unresolved note, open edge and a detected additional column. G releases on that last case. Two known unsafe cases still release under F when both paths omit the same column or misread the same digits. The hidden-column fixture represents identical observed evidence with different underlying truth. It does not simulate a crop detector.

## Linux replication and the common-amount comparison

We repeated the original 48-page run using Python 3.12 and Tesseract 5.5.4 under Ubuntu 24.04 on WSL. We copied the hash-checked English data to local Linux storage and ran three CPU processes. The original page bytes were unchanged. We observed the same aggregate counts as on Windows for text, layout warnings, table columns and the eight routing branches. These checks do not establish byte-for-byte OCR equivalence.

We also rendered [48 additional pages](Access-and-pilot.md#separate-development-batch-for-common-amounts) with seed 8241 and Arial. The 96 page hashes across both batches were distinct. All 48 new pages produced OCR text and all 48 tables had the intended number of ruled columns. Six pages with notes triggered OPEN_SIDE. This flag held the pages without interpreting the footnotes.

| Supplement | Pages | F accepted | F held | Reason for holding |
|---|---:|---:|---:|---|
| Equal amounts in every plan | 24 | 24 | 0 | — |
| Unrelated row changed | 6 | 6 | 0 | — |
| Different amount in last plan | 6 | 0 | 6 | Conflicting amounts |
| Blank plan | 6 | 0 | 6 | Missing support |
| Annual exception on a semester page | 6 | 0 | 6 | Open scope |

In our first development pass the OCR-only control held every common request by construction. We fixed that control to compare the full row on its own. We also changed the common direct prompt to ask for one amount because its parser expects a scalar. At that point no live Phase 2 prompts had run. The original specific prompt is unchanged.

**The corrected OCR-only control and F agreed on all 48 routing decisions.** Each accepted 30 and held 18. F received an injected first nonblank proposal and the generated row. The control received only OCR. Neither result measures Patram accuracy. This experiment establishes no advantage for F over OCR. Keep common mode on hold pending independent labels, real reads and the safety audit.

For the 12-item arithmetic check, eight releases include six correct and two incorrect. Two items go to review and two to abstention. Coverage is 8/12, yield is 6/12 and silent errors are 2/12. Accepted accuracy is 6/8, risk is 2/8 and source accuracy is 5/8. The test also checks the two false abstentions among 11 answerable items and the one release on the sole unanswerable item. This is a crafted test case.

## Reproduce the CPU work

Run from the repository root using a clean Python 3.12 environment. The CPU lock includes the FastAPI dependency lock. The code uses the Phase 1 schemas and does not regenerate them.

~~~sh
python -m pip install -r requirements-cpu.lock
python -m ruff check .
python -m pytest -q
python scripts/smoke.py
python -B starter/check.py
python evaluate.py --mode replay --config configs/experiments.yaml --split smoke --seed 7301
python scripts/check_repository.py
python scripts/check_common.py
~~~

The smoke path uses eight Phase 1 fixtures. It returned five accepts, two reviews and one abstention. The starter check exercised 23 assertions and 64 combinations. The expanded suite includes separate tests for the direct prompt and the OCR-only comparison. The test client emitted one deprecation warning about its HTTP transport. The automated cases also cover interruption and restart, typed amounts, label conflicts, frozen-record integrity, API isolation, the two known misses and the notebook source check.

For a new development batch, put the verified [English](https://github.com/tesseract-ocr/tessdata_best/blob/main/eng.traineddata) and [Hindi](https://github.com/tesseract-ocr/tessdata_best/blob/main/hin.traineddata) files in `private/tessdata`. Match [the configured digests](../configs/scope.yaml). The pilot CPU command checks the English digest before use. Install Edge for the generator or specify another installed Playwright browser channel and log it. Reuse identical page bytes for adjudication, OCR and inference. Do not regenerate over a labelled batch.

~~~sh
python generator/pilot.py --seed 7301
python scripts/phase2.py packets
python scripts/reader_forms.py
python scripts/phase2.py cpu
python scripts/phase2.py audit
python scripts/pilot_diagnostic.py
~~~

The generator writes private pages, HTML, source records, manifest and generator key. The last command recomputes geometry on the saved words, reads the generator records to build injected candidates and writes `private/phase2/injected-diagnostic.json`. It is for development only. The audit command reads the geometry saved at OCR time. When changing geometry, rerun the CPU command before using it for official scoring. Keep code revision, platform and render settings with each output.

## How the modules work

1. [Reader](../src/rowsure/reader.py) preserves raw text, refusal, token alignment, generation time and truncation. One complete JSON fence is allowed. Empty or truncated output, duplicate keys, extra fields, malformed cells and contradictions become faults. A record with a valid status can still fail policy. We retained the direct and structured prompts and added one table-oriented structured variant. No best prompt has been selected.
2. [Runner](../src/rowsure/runner.py) checks image digests, identity and request uniqueness. Its single-writer cache binds request, prompt, image, code, settings, token cap, environment and model digest. It writes a temporary file, syncs and renames it. A restarted batch reuses committed reads. An interruption during a call can repeat that call. Completed output has one record per request and prompt. Faults are retained. Use a fresh versioned run directory for intentional retries.
3. [Location](../src/rowsure/locate.py) receives only rendered pixels and witness words. OpenCV separates horizontal and vertical rules using initial kernels of roughly one thirtieth of the page dimension. The detector preserves empty positions and original boxes. It checks word overlaps, border continuity, unexplained ink, conflicting counts, repeated labels, continuation indicators and note marks. Borderless grouping uses vertical overlap and repeated gaps. It remains experimental for generic lookup. Campus fees require a ruled grid.
4. [Reconciliation](../src/rowsure/reconcile.py) chooses the table and row, orders physical cells and binds the requested column before comparing numbers. Addresses use page ID, one-based table, body row and amount column. When the caption is ambiguous, the fallback requires exactly one matching row and column across the page and checks its amount against the reader candidate. Ambiguous layouts route to review. The builder emits a single unambiguous interpretation or holds the item. The policy accepts bounded lists of at most 16 slots and 32 interpretations. No exhaustive layout search is implemented.
5. [Adapters](../src/rowsure/adapters.py) and [amounts](../src/rowsure/amounts.py) preserve raw labels and compare NFC-normalised text. Fee amounts use exact paise, valid Indian or western commas, optional rupee sign, two decimal places or /-. Nil, dash, blank and numeric zero remain distinct. Generic numbers support decimal precision, signed values, parentheses, currency and percentages. Generic question mode requires a uniquely mentioned visible heading and a corresponding row. Free-form paraphrases may be held. No automatic translation or eligibility inference.
6. [Selector replay](../src/rowsure/arms.py) isolates faults by branch. The [policy](../src/rowsure/policy.py) checks scope, absence, closure, mode, source uniqueness, support and equality. REVIEW and ABSTAIN withhold the amount. A missing column in a specific request yields NEED_COLUMN. The common switch and eligible branches are in [policy.yaml](../configs/policy.yaml). A detected fault takes precedence over a proposed amount.
7. [Degradation](../src/rowsure/degrade.py) makes blur, skew, JPEG compression, glare, right crop and fading at three severities. Use `apply(image, effect, level)` with level 1, 2 or 3. Preserve the original and mark cropped inputs. This is an image generator, not a measured robustness result.

## From private labels to the first live result

Two independent people should each receive one packet under `private/pilot/review`. Each packet contains the same 48 PNGs in a different order, a blank labels file and instructions. No generator answers, OCR or model predictions are included. Keep each reader’s completed JSON separate. Save them as A.json and B.json in that directory. A separate adjudicator resolves every disputed ID using the same fields. The software checks completeness and disagreements. Independence must be verified by the data custodian.

~~~sh
python scripts/phase2.py lock
# If there are discrepancies, rerun with the resolved rows only
python scripts/phase2.py lock --adjudication private/pilot/review/resolved.json
python scripts/phase2.py export
~~~

Run the second lock command only when the first reported unresolved IDs. The seal records agreement, adjudicated IDs, input digests and a digest of the manifest. Existing locks and exports are protected against accidental overwrite. Use a fresh batch for any change. The worker ZIP contains 48 pages, permitted task fields and the seal digest. It excludes all labels and parent or sibling metadata.

First verify model access using the [CPU-only access notebook](../kaggle/access_check.ipynb). Use the private [Kaggle notebook](../kaggle/phase2.ipynb) with the worker ZIP, the authorised HF_TOKEN secret and two T4 GPUs. The notebook reuses the Phase 1 installation and pinned snapshot download. It verifies reviewed Python sources before loading the model. Run `python scripts/build_phase2_notebook.py` after changing an embedded module. The local tests compare the notebook to its generator and compile the cells. They do not qualify hosted execution.

When a teammate runs the model, use the [coordinator checklist](Phase-2-closeout.md). The final cell packages reads.json and run.json into RowSure-Results.zip for private return. The local collector verifies that archive and uses the Linux OCR rerun. The commands below are an alternative for a local worker. Use a fresh output directory with matching witness data.

An equivalent worker with a reviewed snapshot can run the command below. Keep cache and output private. Copy the returned worker directory, including reads.json and run.json, to the local private worker path. Never put the labelled source tree on the GPU worker.

~~~sh
python scripts/phase2.py gpu --root PATH_TO_EXTRACTED_WORKER --snapshot PATH_TO_SNAPSHOT --worker private/worker
python scripts/phase2.py freeze
python scripts/phase2.py score
~~~

The GPU command defaults to block_json. Use `--block block_table` only for a logged alternative on development pages with a separate output directory. The 96 calls are the planned 48 direct and 48 structured reads for one prompt pair. An additional experiment costs additional calls. Avoid tuning on evaluation data.

The [scorer](../src/rowsure/metrics.py) refuses incomplete batches, duplicate IDs, changed hashes and injected reads. Freeze writes predictions and checksum before score joins the sealed labels. Score writes ledger.json and summary.json. Recompute in a separate output directory when comparing experiments. The ledger records cell availability, matching witness values, sources used and outcomes. A wrong physical source remains a separate failure even when the amount matches. No replacement answer is generated.

### What would change the pilot decision

Report initial decisions on every request. Among accepted answers, accuracy and selective risk sum to one when any answer is released. Divide correct and incorrect releases by all requests to obtain yield and silent error incidence. Their sum must equal coverage. Report review and abstention independently. Use unanswerable items for the wrong-release denominator and answerable items for false abstention. Undefined rates stay null. Report source and joint correctness, structured faults, direct successes lost and recorded time. Per-branch seconds attribute shared OCR and model calls to each relevant branch. Never sum them as wall time.

Inventory must block errors on at least two distinct parents when moving from U to I, losing no more than one correct release per block. Fewer than two B1 error parents makes the pilot inconclusive. Common mode also needs gains with correct physical sources on three distinct common parents, zero new wrong releases and zero unsafe closures. A release with missing or incorrect sources blocks advancement. The default is hold. Supply `--traps-passed` only after a separate documented safety audit. The current specific-only pilot cannot meet this requirement. Compare OCR alone at the same workload and document whether the model adds value.

## Local review API

Run `python -m uvicorn rowsure.api:create_app --factory --app-dir src --host 127.0.0.1` and use the local /docs page. This synchronous fixture service uses SQLite with foreign keys, opaque session tokens, an immutable initial decision and append-only resolutions. Only an exact fixture file and task match replays a fixture. Other pages return REVIEW with NO_FIXTURE. It does not perform live inference. Keep this development service on loopback.

| Route | Input and expected behaviour |
|---|---|
| POST /v1/pages | Multipart file, approved=true, source=fictional or public, page_index starting at 0. Returns 201 with dimensions, IDs and a session token. Rejects oversize bytes with 413, wrong type with 415, invalid consent, source or page with 422. |
| POST /v1/requests | Send X-Session-Token and Idempotency-Key. Provide page_id, adapter, mode and task fields. Returns 202. Repeating a key with different content returns 409. |
| GET /v1/requests/{id} | With X-Session-Token returns fixture mode, decision ID, initial decision, source references and resolution version. Wrong sessions return 404. |
| GET /v1/pages/{id}/preview | Authenticated source PNG only. No caching. |
| POST /v1/decisions/{id}/resolutions | Review only. Send expected_version, action manual or unresolved and value or null. Returns 201. A stale version returns 409. |
| DELETE /v1/sessions/{id} | Returns 204 after cascading deletion and a foreign key check. Expired rows are purged on startup and on database access. |

The approved source declaration is a user assertion. It cannot detect a misdeclared bank statement. Never submit personal identity, bank, medical or payment records. Admission restrictions are enforced after multipart processing. A network deployment would require a request-size limit before multipart decoding, deployment authentication and an expiry scheduler.

## Experiment status and remaining work

- **P2 and P4.** We used generator-based resolution after 48 disagreements. The [live audit](Phase-2-results.md) includes the decision, error counts and the scope of the evidence. Raw reads, reference files and the error ledger remain private.
- **I1, I3, I5 and I6.** Local API, layout traps, branch isolation, cache restart and two-platform OCR checks ran. The GPU log establishes runtime for a completed batch. It does not demonstrate interruption recovery on Kaggle.
- **D1 and D2.** The six previously seen notices remain development material. The independent custodian still needs to check permissions, allocate unseen institutions and validate separation with the [split checker](../scripts/check_splits.py). See [data protocol](Data-protocol.md).
- **I2 and study.** One direct and one structured prompt ran. No ranking across alternative prompt versions is available. The [study rotation](../study/rotation.md) is a proposal. Attendance by 18 adults remains unconfirmed.
- **Integration.** Keep the fixture smoke test and development replay available. Re-evaluate on fresh pages before enabling release. Never tune against held-out answers.
