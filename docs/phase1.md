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

The second GPU run retrieved the pinned model snapshot and hashed 44 files. Its device map covered 38 entries across the two T4s (17 on GPU 0 and 21 on GPU 1). Python 3.13.16, PyTorch 2.11.0+cu130, CUDA 13.0 and Transformers 4.57.6 were observed. The official helper and adapter agreed exactly on chat text, input token IDs, image tensor shape, generated IDs and raw response. The adapter generated 1,185 output tokens in 102.77 seconds without a reported fault. The profiling pages failed to render because the platform lacked the selected system font. The notebook now uses a Pillow bundled font when necessary. A third run is required to finish six-page profiling and stress qualification.

## Data

The generator produces 24 fictional parent/sibling pairs. Store the resulting images and keys privately, record independent visible labels before scoring, and keep blind institutions isolated from tuning. An online public notice is a candidate source until its rights, page eligibility, institution and template group are verified. Record source URLs and rights decisions, and obtain explicit clearance as needed for cloud processing or redistribution.

## Foundation scope

CPU fixture sanity, strict contract validation, rendering, OCR choice, synthetic development generation and the fake end-to-end path are implemented. Live GPU qualification, independent blind-data custody, and human study logistics are separate completion gates tracked in the private project status.
