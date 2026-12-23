# Phase 1 foundation verification

## Reproduction

From a clean checkout, create the Python 3.12 environment using `requirements-cpu.lock`. Run `python -B starter/check.py`, `python -m pytest`, `ruff check .`, `python scripts/check_repository.py`, and `python scripts/smoke.py`. The smoke page is generated at `private/phase1/smoke.html`.

The eight fixture requests exercise the common, specific, row, question, fault, absent, missing-column and demo cases. The expected replay counts are N=8, A=5, R=2, Z=1, C=5, W=0. These are synthetic integration fixtures; model accuracy and real-document safety are measured separately.

## Interface contracts

The eight Pydantic records in `src/rowsure/contracts.py` have corresponding JSON schemas under `schemas/`. All records preserve the run, page hash, arm and schema version. Specific requests may omit a column, nullable headings cannot establish support, and non-accept decisions have null values. Campus fees and generic printed numbers use separate grammars. The gate consumes evidence rather than images, gold answers or OCR confidence.

Any contract change requires review, fixture and schema regeneration, and the full CPU tests. The `contracts-v1` tag marks the Phase 1 interface snapshot.

## OCR qualification

The identical 130 fictional cell images were scored on Windows and Linux. The 100 numeric cells included Indian grouping, currency symbols, and slash-dash endings. Thirty headings included 20 Hindi strings. Both runs gave the same counts.

| Engine | Correct amounts | Wrong valid amounts | Exact clean Hindi headings |
|---|---:|---:|---:|
| RapidOCR + ONNX Runtime | 83/100 | 0/100 | 0/10 |
| Tesseract + tesserocr | 87/100 | 8/100 | 10/10 |

Tesseract is the selected engine under the planned Hindi criterion. The numeric errors motivate conservative evidence checks in later integration. This experiment used known cell crops. Whole-page witness extraction was additionally exercised on the linked public demo notice.

## GPU qualification

The notebook under `kaggle/` records the frozen Patram revision, file hashes, device placement, adapter parity, input shapes, timing and stress results. It requires a private notebook with an enabled read-only Hugging Face secret and dual T4 accelerator.

The final Kaggle run completed successfully. The pinned snapshot contains 44 hashed files, identical to the version 2 snapshot. The device map covered 38 entries across both T4s (17 on GPU 0 and 21 on GPU 1), with no CPU or disk placement. The environment used Python 3.13.16, PyTorch 2.11.0+cu130, CUDA 13.0 and Transformers 4.57.6. Official-helper and adapter outputs matched exactly on chat text, input token IDs, pixel tensor shape, output token IDs and raw response. The adapter generated 1,185 tokens in 103.72 seconds without a generation fault.

The first and third runs stopped during Kaggle secret access. Saving through the web editor with `HF_TOKEN` checked resolved the issue. The second run completed parity and stopped during the synthetic image profile because a system font was unavailable. The final run uses the portable Pillow font fallback.

### Six-page profile

Each mode generated six responses on the same six fictional fee pages. Medians include the generation call and synchronization; token throughput depends on output length.

| Mode | Calls | Input / output tokens per call | Median seconds | Median tokens/s | Cap hits | Peak allocated memory, GPU 0 / 1 (GiB) |
|---|---:|---:|---:|---:|---:|---:|
| B0 direct | 6 | 1,982 / 3 | 2.61 | 1.15 | 0 | 7.58 / 8.52 |
| B1 compact structured profile | 6 | 2,003 / 96 | 9.60 | 10.00 | 0 | 7.60 / 8.52 |

Both modes copied the six requested amounts literally. Every abbreviated B1 response used a null `status`, which the strict parser rejects. Record those six as parser faults when evaluating the structured pipeline. The full JSON prompt specifies the allowed status strings and will be compared in Phase 2. These results establish runtime feasibility on a small synthetic profile. The raw profile contains 594 token scores and 594 aligned character-offset pairs, final token IDs, per-call timing, and peak allocated and reserved memory.

At 150 dpi the processor returned tensor shape `[16, 729, 588]`; at 300 dpi it returned `[25, 729, 588]`. Preserve the 200 dpi rendering default. Higher resolution can increase vision crops up to the processor limit, so resolution remains a measured factor in hard-page testing.

### Stress qualification

| Case | Observed result |
|---|---|
| Leading zero | Copied `00120` literally |
| Blank image | Explicitly stated that the table and amount were unreadable |
| Forced one-token cutoff | Partial `120`, `TOKEN_CAP` fault |
| Largest image (12 MP) | Copied `12000`, no generation fault |
| Changed crop | Copied `12000`, no generation fault |
| Normal | Copied `12000`, no generation fault |

All six records were retained. An apparent amount from the cropped image still requires independent scope and evidence checks in the full pipeline.

## Data

The generator produced 24 fictional parent/sibling pairs (48 pages, 24 hard-design pages). The hard pages use 15 px font on 1,400 × 1,550 px images. Reviewing the pinned processor's overlapping tile algorithm estimates a vertical local-view scale of 0.93 and Arial digit ink height of about 11 px before resizing, yielding approximately 10 px in the local view. Keep this setting for development and verify legibility independently before scoring. The public notice search shortlisted 97 visually screened fee-table pages from 16 institutions. Those candidates were reviewed during Phase 1; use a separate custodian to recruit and seal unseen holdout sources. Source and rights records remain private until appropriate clearance.

## Foundation scope

CPU fixture sanity, strict contract validation, rendering, OCR choice, synthetic development generation, the fake end-to-end path and the live GPU qualification were verified. GitHub `main` is protected by one required PR approval, a passing `cpu` check, and blocked force-pushes and deletion. CI passed at the contract tag; the subsequent feature branch adds encrypted-PDF regression tests and the portable Kaggle font fix. Independent blind-data custody, pilot adjudication, benchmark eligibility and human study logistics remain tracked for the evaluation phases.
