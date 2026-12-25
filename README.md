# RowSure

RowSure is a document table lookup prototype for BharatGen Track 3. Given a page and a request, the intended system uses frozen Patram and independent OCR to release a supported printed amount (ACCEPT), request human review (REVIEW), or identify confirmed absence (ABSTAIN). Every non-accept decision has a null value.

## Evaluation

The [Phase 4 synthetic report](release/phase4/README.md) covers 120 requests, eight arms and an audit of five disputed crop labels. The [Phase 3 report](REPORT.md) records verifier selection and calibration limits.

## Phase 2 pilot

The [live development pilot](docx/Phase-2-results.md) is complete. Patram returned 96 records across 48 fictional pages. The full verifier held every request, so automatic release stays off pending a revised prompt and fresh evaluation. The evaluation used generator-checked references without third-person adjudication. Read the [one-page decision](docx/RowSure-Phase-2.docx) or [technical runbook](docx/README.md). The local API still uses fixtures.

## Phase 1 foundation

Python 3.12, uv, and the CPU lock are required. Run these commands from the project root:

```powershell
uv venv --python 3.12
uv pip sync requirements-cpu.lock
uv run --no-project python -B starter/check.py
uv run --no-project python -m pytest
uv run --no-project python scripts/smoke.py
uv run --no-project python evaluate.py --mode replay --config configs/experiments.yaml --split smoke --seed 7301
```

The smoke demo writes `private/phase1/smoke.html` (open it in a browser). It uses explicit synthetic fixtures and exercises the record interfaces, pure gate, HTML decision and evaluation counts. These counts are for software sanity only. Real image reconciliation, layout closure and blind evaluation are future phases. See [Phase 1 verification](docs/phase1.md) for the reproducibility steps and OCR comparison.

### OCR

The CPU environment contains Tesseract via `tesserocr`. Download the English and Hindi data files from `tessdata_best` into `private/tessdata` and verify the hashes in `configs/scope.yaml`. The OCR comparison uses a separate development environment with `requirements-ocr-comparison.in`. Its raw files and run evidence are kept in private storage. The public demo notice is linked in `configs/licences.csv`; its PDF is not distributed here.

### Patram

Use an authorized Hugging Face account. In a private Kaggle notebook with internet and GPU T4 × 2, configure `HF_TOKEN` in Kaggle Secrets and use `kaggle/phase1.ipynb`. The notebook checks the model revision and reviewed source hashes, uses an FP16 split across the two GPUs, and writes run evidence. The pinned overlay preserves Kaggle's working CUDA/PyTorch build. Never put tokens or model weights in Git. Only public/cloud-permitted or fictional pages belong on Kaggle.

### Synthetic development corpus

With Microsoft Edge installed, run `python generator/pilot.py` using the CPU environment. It writes 24 parent/sibling pairs and generator keys under `private/pilot`. Independent visible labels and adjudication are required before scoring. Pilot data is for development only.

## Contract changes

`src/rowsure/contracts.py` is the source for JSON schemas in `schemas/`. The `contracts-v1` tag identifies the Phase 1 interface snapshot. Regenerate fixture schemas with `python scripts/build_fixtures.py` after an approved contract change. Review all contract changes with the team.

## License

Apache-2.0. Third-party model, notice and benchmark rights are recorded separately.
