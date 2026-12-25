# Step-by-Step Guide: What to Do After Phase 3

> Superseded for this submission by the project owner's single-researcher workflow. Follow [the Phase 3 closeout](phase3_closeout.md) and freeze.json. BF16 parity and independent reader/custodian requirements below are dropped for this version. The retained calibration split has 87 requests; S/common-off is the tie-rule fallback with zero demonstrated answer coverage. The prepared Phase 4 worker covers the 120-image self-sealed synthetic holdout. Natural, photo, handwriting and benchmark strata remain unavailable.

Use the `phase3` checkout to run Patram on Kaggle, select the shipped arm from calibration, and freeze the configuration before blind inference and scoring.

---

## Step 1: Save and Push Your Code
From the repository root:

1. Check what changed:
   ```bash
   git status
   ```
2. *(Optional)* Remove `docs_org.md` at the root if you don't want to commit it:
   ```bash
   rm docs_org.md
   ```
3. Stage, commit, and push your Phase 3 work:
   ```bash
   git add -A
   git commit -m "Implement Phase 3 (v3.0-v3.7)"
   git push
   ```

---

## Step 2: Set Up Kaggle & Hugging Face (One-Time)
Your laptop doesn't have a GPU to run the 7B Patram AI model, so you run it on Kaggle:

1. **Hugging Face**:
   - Make sure your Hugging Face account has been granted access to `bharatgenai/Patram1.5-7B`.
   - Create a **read-only** access token in Hugging Face Settings → Access Tokens.
2. **Kaggle**:
   - Sign in to your personal Kaggle account.
   - When creating a notebook:
     - Set **Privacy** to **Private**.
     - Turn **Internet** **ON**.
     - Under **Add-ons → Secrets**, add a secret named `HF_TOKEN` with your Hugging Face token and check the box to enable it.

---

## Step 3: Verify Model Access on Kaggle
1. Upload `kaggle/access_check.ipynb` to a private Kaggle notebook (CPU is fine, Internet ON, `HF_TOKEN` enabled).
2. Click **Run All**.
3. Confirm it prints:
   `Verified Hugging Face identity and access to the pinned Patram config.`

---

## Step 4: Run the AI Model on Kaggle (GPU)
1. Upload only label-free worker inputs as a **Private** dataset. Include `tasks.json` with a list of `{request, page}` records and the corresponding images in `pages/`. Each `page.image_path` is relative to the dataset root. Set `WORKER_DATASET` in the notebook to the Kaggle dataset slug. The notebook downloads the pinned snapshot with `HF_TOKEN` unless the private input already contains a reviewed `snapshot/`.
2. Upload `kaggle/run_shard.ipynb` to a private Kaggle notebook:
   - Set **Accelerator** to **GPU T4 × 2** (with `PRECISION = "fp16"`), or a **20 GB+ GPU** (with `PRECISION = "bf16"`).
   - Attach your worker input dataset.
   - Enable `HF_TOKEN` in this notebook and select **Save Version → Save & Run All** for downloadable outputs. Set `ROWSURE_REF` to the same Git commit for both precision runs.
3. Download `reads.json` and `run.json` from `/kaggle/working/shard_out/0/` for the default single shard. Keep the raw outputs private.
4. Run the same 24 pilot pages in both precisions. BF16 needs one GPU with native BF16 support and at least 20 GB, such as an L4. Compare the chosen arm with `python scripts/compare_phase3_precision.py --pilot PATH --fp16 PATH --bf16 PATH --tessdata private/tessdata --arm ARM`. Supply the extracted pilot dataset and the two shard output directories. The check allows at most one changed decision out of 24.
5. Have a teammate import `kaggle/judge_demo.ipynb` privately under their own Kaggle account. Enable their approved `HF_TOKEN`, select the accelerator matching `PRECISION`, and run all cells. The default sample is a synthetic fixture tracked in the repository. Send the final decision and any short error privately.

---

## Step 5: Collect Human Labels ("Gold") & Pick Your Shipped Arm
1. Have the researcher prepare the 90 calibration requests and corresponding label-free worker input. Run the shard notebook with that dataset for both B0 and B1 reads. Keep the blind split separate and have the independent custodian retain its adjudicated gold through the freeze.
2. After two independent labellers and adjudication, assemble the pilot and calibration records in the JSON format in Step 7. Run `python evaluate.py --mode replay --config configs/experiments.yaml --split calibration --seed 7301 --items private/pilot-and-calibration.json --calibration-scores private/calibration-scores.json`. The CLI calls `select_shipped_arm(...)`, prints the winner, and saves the candidate scores.
   - Each record also needs `complete`, copied from the adjudicated label: `true` when the full scope was visible, otherwise `false`.
   - `source_cell` entries may start with the page ID or the request ID. Amounts are compared by value, so `12,000` and `12000` match.
   - A wrong common-mode release by any candidate, or a decision by F on an incomplete scope, switches common mode off and rescores every arm. If the output says `"allowed": false`, set `allow_common: false` in `configs/policy.yaml` before the freeze.
   - If the output contains `warning`, no candidate released an answer. Do not treat the printed arm as a finding.

---

## Step 6: Freeze the Code (`freeze-v1`)
Once you are happy with your prompts, arm choice, and gold labels, lock everything down **before** running final blind evaluation:

```bash
python scripts/freeze.py \
  --shipped-arm F \
  --gold-sha256 CUSTODIAN_SEAL \
  --calibration path/to/calibration-scores.json \
  --out freeze.json

git add freeze.json
git commit -m "Freeze Phase 3 configuration (freeze-v1)"
git tag freeze-v1
git push --tags
```
Replace `F` with the winner from Step 5 and use the custodian's seal. Run blind inference only after recording and tagging the freeze.

---

## Step 7: Score Your Results Locally (Phase 4)
After the blind predictions are fixed, join each request and page with its B0/B1 reads, OCR witness and released gold. Save a private JSON array with `request`, `page`, `reads` (a mapping from `B0` and `B1` to the original reads), `witness`, and `gold` for each request. Set each request's arm to the frozen shipped arm. Replay needs no GPU and makes zero model calls.

```bash
python evaluate.py \
  --mode replay \
  --config configs/experiments.yaml \
  --split blind \
  --seed 7301 \
  --items private/blind-replay-input.json \
  --out private/eval/blind
```

This writes all 10 report files (`manifest.json`, `predictions.jsonl`, `decisions.jsonl`, `metrics.csv`, `slices.csv`, `paired.csv`, `risk_coverage.svg`, `accuracy_review.svg`, `failures.md`, `resources.json`) into `private/eval/blind/`.

---

## Optional: Running Local OCR or the Review Web UI
- **Local Tesseract OCR**: Download `eng.traineddata` and `hin.traineddata` from [`tessdata_best`](https://github.com/tesseract-ocr/tessdata_best) into `private/tessdata/` (matching the hashes in `configs/scope.yaml`).
- **Local Review Web UI**:
  ```bash
  python -m uvicorn rowsure.api:create_app --factory --app-dir src --host 127.0.0.1
  ```
  Then open `http://127.0.0.1:8000/docs` in your browser.
