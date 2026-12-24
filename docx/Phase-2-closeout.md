# Phase 2 | Coordinator checklist

**Status before model inference.** We have a validated batch of 48 named-column pages, its Linux OCR records, two independently shuffled blank forms and a separate 48-page common-mode exercise. We have zero independent submissions on file and zero live Phase 2 reads. No accuracy gain, winner or P4 promotion can be claimed.

## Which file goes to whom?

| Recipient | Send now | Return | Keep separate |
|---|---|---|---|
| Prabhav or another approved Patram operator | `RowSure-Prabhav.zip` containing only [instructions](Prabhav.md) and two notebooks | CPU access status and dual T4 availability | No tokens, labels or private source directory |
| Reader A | Only `Reader-A.html` from the original pilot | `A.json` | No B submission, OCR, results or generator files |
| Reader B | Only `Reader-B.html` from the original pilot | `B.json` | No A submission, OCR, results or generator files |
| Adjudicator, if required | Disputed rows and their original pages, after both submit | `resolved.json` | No predictions |
| Approved operator after the lock | `worker.zip` | `RowSure-Results.zip` with 96 records | Keep all transfers private |

Each reader opens their own HTML offline and checks the visible row, heading, amount, period and sources. Record each page, then export all 48. See [reading instructions](Access-and-pilot.md#two-independent-readers). Reader identity and independence must be verified separately. Do not copy a generator answer key or use one person twice.

## Local commands

Run from the repository root with the CPU environment. These commands need no account access. The defaults use the original batch under `private/pilot` and the matching saved Linux witness file at `private/main-linux-fast/witnesses.json`. For another machine, use the [runbook](README.md) and pass `--ocr PATH` with the corresponding saved OCR file. Keep original page bytes unchanged.

~~~sh
python scripts/handoff.py check
python scripts/handoff.py pack
~~~

The pack command creates `private/RowSure-Prabhav.zip` once. It checks the notebooks against their generator and rejects saved outputs. The check command verifies IDs, page hashes and the matching OCR records. The initial state should say pending for A, B, lock and worker.

Save the two original exports in `private/pilot/review`. After independent completion is confirmed, run the following command.

~~~sh
python scripts/handoff.py prepare
~~~

If the labels differ, the command stops and writes `disputes.json` in the review directory. Have a third reader check the indicated pages. Save a JSON array with one complete label object per disputed ID, using the same fields as A or B, as `resolved.json`. Record reasoning separately. Repeat prepare. A successful run prints the initial agreement and verifies every file in the label-free `private/pilot/review/worker.zip`. Send just that file privately to the operator. Preserve all originals.

Store the returned ZIP unchanged as `private/RowSure-Results.zip` and run the following command.

~~~sh
python scripts/handoff.py collect
~~~

The importer rejects extra files, wrong revision or prompt, changed inputs, a mismatched label seal, incomplete or duplicate pairs, injected records and missing raw text for successful calls. It checks the recorded dual-T4 settings. These consistency checks cannot prove the identity of the operator. It freezes all predictions before joining labels. It writes `P4.md`, `ledger.json`, `summary.json`, predictions and checksums in `private/phase2-live`. An existing evaluation is preserved. The ZIP remains the raw archive.

## Decision meeting

Review the paired B0 and B1 counts, structured failures, lost direct answers, OCR-only results, wrong releases, review load and physical source accuracy. Do not treat failures as correct answers. Fewer than two distinct B1 error parents makes the inventory finding inconclusive. Inspect every wrong release and the fault count before accepting any automated recommendation. With no common questions in this batch, keep common mode on hold.

The [separate development comparison](README.md#linux-replication-and-the-common-amount-comparison) used injected reads. The six previously viewed notice editions are development material. Unseen allocations, rights, Hindi review and 18 adult volunteer confirmations still require the team and the independent custodian. The [proposed study rotation](../study/rotation.md) balances all six screen orders across three laptops. Do not count reader or test sessions as volunteer sessions. Publish only approved aggregates after review.
