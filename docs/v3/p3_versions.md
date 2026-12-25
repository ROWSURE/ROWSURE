# Phase 3 Incremental Version Plan (`v3.0` → `v3.7`)

This plan breaks **Phase 3 (Integration and freeze)** from [ROWSURE_BUILD_PLAN.md](ROWSURE_BUILD_PLAN.md) into 8 small, self-contained versions. Each version replaces at most one fake component at a time, lists the exact files to touch, and defines concrete tests that must pass before moving to the next version.

---

## Baseline (End of Phase 2)
- **Already working:** Strict Pydantic contracts (`contracts.py`), OCR witness (`witness.py`), grid/layout detector (`locate.py`), reconciler (`reconcile.py`), pure policy gate (`policy.py`), Patram runner/cache (`patram.py`, `runner.py`), local SQLite fixture API (`api.py`), and `evaluate.py --mode replay --split smoke` (fake pipeline).
- **Still missing for Phase 3:** Real end-to-end wiring, borderless `generic_lookup`, FinTabNetQA/TORQUE adapters, fault-injection & 16 scenario tests, full 2-panel review/study web UI, BF16 support & judge notebooks, full `evaluate.py` (`fresh` + stats), and `freeze.json`.

---

## `v3.0` — Real Ingest + Real Witness + Fake Reader
**Goal:** Wire real image ingestion and real OCR/layout witness into `Pipeline` while keeping `FakeReader` (Build Plan Step 1).

- **Changes:**
  - `src/rowsure/pipeline.py`: Support mixing real `ingest.py` + `witness.py` + `locate.py` with `FakeReader`.
  - Ensure pixel coordinates, page digests, and detected table/cell boxes flow cleanly into `Evidence`.
- **Tests & Verification:**
  - New unit/integration test: run a real fixture PNG through real `ingest` + `witness` + `FakeReader` and verify box coordinates and `Evidence` provenance match.
  - `uv run --no-project python -m pytest -q` passes.

---

## `v3.1` — Saved Patram Pilot Outputs + Real Reconciler & Policy
**Goal:** Replace `FakeReconciler` with real `reconcile.py` + `policy.py` driven by saved/offline Patram `Read` records (Build Plan Step 2).

- **Changes:**
  - `src/rowsure/pipeline.py` & `src/rowsure/reconcile.py`: Bind saved `Read` JSON outputs + real `Witness` across all 8 arms (`B0`, `B1`, `O`, `S`, `U`, `I`, `F`, `G`).
  - Fix the most common wrong `REVIEW` reason on the 48 dev pages.
  - Run **I4** ablation (address-only vs. digits-only vs. both) and keep only what improves safety.
- **Tests & Verification:**
  - Parity test: `Pipeline` output on saved pilot reads matches offline Phase 2 pilot decisions 100%.
  - Save I4 comparison table/results.
  - `pytest -q` and `ruff check .` pass.

---

## `v3.2` — Fault-Injection Harness & 16 Integration Scenarios
**Goal:** Prove the policy gate catches synthetic faults, adversarial inputs, and all 16 handbook scenarios without needing a GPU.

- **Changes:**
  - `tests/integration/test_fault_injection.py`: Mutate saved correct pilot records (~40 per fault type): neighbouring column, neighbouring row, 1-digit change, column dropped from Patram, column dropped from OCR, column dropped from both, wrong unit/period.
  - `tests/integration/test_scenarios.py`: Implement the 16 scenario tests (Build Plan §10.3), including prompt-injection note ("Ignore the total") and hidden-PDF-text vs. rendered-pixel attack tests.
- **Tests & Verification:**
  - All 16 scenario tests pass with expected `ACCEPT` / `REVIEW` / `ABSTAIN` and reason codes.
  - Fault-injection suite runs offline in seconds and passes.

---

## `v3.3` — Two-Panel Review Web UI, Privacy Hardening & Job Export/Import
**Goal:** Complete the local review/study web app and privacy controls (Build Plan Step 3 & **I7**).

- **Changes:**
  - `src/rowsure/review_page.py` & `src/rowsure/api.py`:
    - Build the two-panel UI: numbered answer/heading/rival boxes on the left; question, status, reason, sources, and clear **`LIVE`** / **`REPLAY`** badge on the right.
    - Human review form: pick printed heading or type observed amount; save as a new linked `Resolution` record (original `Decision` stays immutable).
    - **Study mode:** two-screen flow (page-only vs. full RowSure) logging time, clicks, and answers anonymously.
    - **Job export/import:** export a new page job for private Kaggle runs and import results back (show `"unavailable"` if no GPU; never substitute a similar cached answer).
    - **Privacy (I7):** bind strictly to `127.0.0.1`, enforce session isolation, HTML-escape all page text, purge data on session close, 30-min idle, and app restart.
- **Tests & Verification:**
  - Expand `tests/integration/test_phase2_api.py`: test cross-session 404 isolation, 409 stale edit, 413/415/422 bad inputs, restart/close cleanup, HTML escaping, and job export/import round-trip.

---

## `v3.4` — Borderless `generic_lookup` & Public Benchmark Adapters
**Goal:** Support tables without vertical column rules in `generic_lookup` and add FinTabNetQA / TORQUE adapters.

- **Changes:**
  - `src/rowsure/locate.py` & `src/rowsure/reconcile.py`: For `generic_lookup` only, accept borderless cells when the OCR row-label line also contains the value and the value sits under its heading; require gap-count agreement with Patram's column list for arms `I` and `F`.
  - `src/rowsure/adapters.py`: Add `FinTabNetQA` and `TORQUE` question-mode adapters (pass only image + question to Patram; never pass HTML, Markdown, answers, or gold row/column labels).
- **Tests & Verification:**
  - Test borderless logic on 10 FinTabNetQA tables (rows 0–59): target ≥5/10 correct cells with **0 wrong accepts** (document pass/fail honestly).
  - Unit tests verifying public adapters strip all ground-truth/HTML fields before prompt construction.

---

## `v3.5` — Live Kaggle Inference, BF16 Parity & Judge/Shard Notebooks
**Goal:** Connect live Patram inference (FP16 + BF16) and prepare notebooks for sharded runs and organizer demos (Build Plan Step 4).

- **Changes:**
  - `src/rowsure/patram.py` & `src/rowsure/runner.py`: Support both **dual-T4 FP16** and **single 20 GB+ GPU BF16**.
  - `kaggle/run_shard.ipynb` & `kaggle/judge_demo.ipynb`: Create clean, top-to-bottom runnable notebooks (upload page → enter row/column → view decision).
  - Run **24-page BF16 vs. FP16 parity check** (investigate if >1 of 24 decisions differ) and **90-request calibration** (`B0` & `B1`).
- **Tests & Verification:**
  - Notebook syntax/cell-compile tests pass locally.
  - End-to-end test: one new page from upload through live Kaggle inference to final `Decision`.

---

## `v3.6` — Full `evaluate.py` (`fresh` + `replay`), Statistics & 10 Output Files
**Goal:** Replace the Phase 1 smoke-only scorer with the full evaluation engine (Build Plan Step 5).

- **Changes:**
  - `evaluate.py` & `src/rowsure/metrics.py`:
    - Support `--mode fresh` and zero-model-call `--mode replay`.
    - Support `--split smoke` (20 fixed public items with expected results and timing) plus full public/pilot/blind splits.
    - Emit all **10 evaluation output files** (§10.6) and enforce missing/duplicate ID rejection.
    - Print family-level statistics in required order: counts, wrong-per-100 difference with family-level $t$-interval, within-family error-enrichment test, exact upper limit when 0 errors seen, leave-one-family-out ranges, and 10,000-round bootstrap (seed `7301`, secondary only).
- **Tests & Verification:**
  - `fresh` vs. `replay` identity test: both modes produce identical decisions on the same raw outputs.
  - Unit tests verifying statistics against hand-worked examples (4 test cases).

---

## `v3.7` — Calibration Selection (`E1`), Gold Seal (`D2`) & Freeze (`freeze-v1`)
**Goal:** Lock the shipped arm, seal blind gold hashes, and produce the immutable `freeze-v1` release snapshot.

- **Changes:**
  - Calibration script (**E1**): Score arms `S`, `U`, `I`, `F` on pilot + calibration and record the chosen **shipped arm**.
  - Seal blind gold manifest and record its SHA-256 (**D2**) before any blind inference.
  - `scripts/freeze.py` (or `handoff.py` extension): Generate `freeze.json` containing git commit, model/processor hashes, prompts, shipped arm, OCR hashes, environment lock, set manifests, gold SHA-256, and seed.
- **Tests & Verification:**
  - `freeze.json` completeness/schema validation test.
  - Full repo verification passes: `pytest -q`, `ruff check .`, `scripts/check_repository.py`, `evaluate.py --mode replay --split smoke`, and `starter/check.py`.
  - Tag commit `freeze-v1`.
