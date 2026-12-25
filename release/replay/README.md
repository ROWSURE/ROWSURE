# RowSure CPU replay

From the repository root, use Python 3.12 with requirements-cpu.lock installed.
The replay uses saved Patram and OCR records. It needs no GPU, login, OCR
installation outside the lock, or Windows font.

```sh
python -B scripts/reproduce.py
python -B scripts/reproduce.py --all
python -B scripts/reproduce.py --split pilot
python -B scripts/reproduce.py --reads path/to/reads.json
```

The default command checks all 960 Phase 4 statuses and values, including
the four arms hidden from the short table. A changed status or value exits
nonzero. Right and wrong use the frozen evaluator's source checks. The
one-line summary follows the saved request arm, S for Phase 4 and F for
the pilot. Use the S row to read shipped performance on either split.

## Data and provenance

- Phase 4 contains 120 synthetic pages generated with arm S. The manifest
  and tasks use file SHA-256. Gold uses the canonical seal in rowsure.freeze.
  The sample pages/eval-1-1-clean.png has SHA-256
  `690bc0e0f6dfaeb7b5cf6dd34e41d8574290c1319bbb21eca35a232f313b5d17`.
- The pilot contains 48 original fictional worker images, the locked labels
  and the corrected Round 2 witnesses. Page paths are relative to each split.
  Both splits reconstruct the locked reads in task order, B0 then B1.
- calibration.json contains the 87 calibration IDs with links, source and
  page hashes, labels and the seven recorded common-off decisions.
  The institutional images and OCR remain private.
- The annotated freeze-v1-r2 tag was created at 12:38:25 UTC on 25 December
  2026. The archived run metadata records the parent inference commit but
  omits the GPU start time. Windows locked at 13:22:55.191135 UTC and opened
  scoring gold at 13:22:55.199475 UTC. Linux locked at 13:26:42.029540 UTC
  and opened scoring gold at 13:26:42.053008 UTC. The GPU start relative
  to the tag remains PENDING.

## Route D

Use the shard notebook with one shard and either all pages or the first
20 in tasks.json order. Before the data reaches main, attach tasks.json
and pages/ and set WORKER_ROOT. For the demo attach the clean PNG.
The notebooks check out the frozen code separately from the data.

Keep run.json beside the returned reads.json to display runtime metadata.
Missing metadata prints PENDING. The comparison replaces only the Patram
reads and reports changes against the same saved OCR and trace rows.
A 20-page comparison covers 160 decisions. This is a reproduction on
unsealed pages.
