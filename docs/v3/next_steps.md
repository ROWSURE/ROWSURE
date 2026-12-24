# Step-by-Step Guide: What to Do After Phase 3

Phase 3 software (`v3.0`–`v3.7`) is built and verified on your laptop. Follow these steps in order to run the live AI model on Kaggle, freeze your configuration, and score your final results.

---

## Step 1: Save and Push Your Code
From `/home/prathamgbhat/Desktop/hack/Repo/ROWSURE`:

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
1. Upload your worker input dataset (containing `tasks.json` and the `snapshot/` model files) to Kaggle as a **Private** dataset.
2. Upload `kaggle/run_shard.ipynb` to a private Kaggle notebook:
   - Set **Accelerator** to **GPU T4 × 2** (with `PRECISION = "fp16"`), or a **20 GB+ GPU** (with `PRECISION = "bf16"`).
   - Attach your worker input dataset.
   - Click **Run All**.
3. Download `reads.json` and `run.json` from `/kaggle/working/shard_out/`.
4. *(Parity check)* Run the 24 pilot pages in both `fp16` and `bf16` and confirm at most 1 of 24 final decisions differs using `compare_precision_decisions`.
5. *(Judge check)* Have a teammate upload `kaggle/judge_demo.ipynb` in their Kaggle account and run it top-to-bottom on a sample page.

---

## Step 5: Collect Human Labels ("Gold") & Pick Your Shipped Arm
1. Have your researcher/labellers finish double-labelling and adjudicating the calibration and blind pages (`gold.json`).
2. Run calibration (**E1**) with `select_shipped_arm(...)` on your pilot + calibration outputs to pick the best safe arm (`S`, `U`, `I`, or `F`).

---

## Step 6: Freeze the Code (`freeze-v1`)
Once you are happy with your prompts, arm choice, and gold labels, lock everything down **before** running final blind evaluation:

```bash
cd /home/prathamgbhat/Desktop/hack/Repo/ROWSURE
uv run --no-project python scripts/freeze.py \
  --shipped-arm F \
  --gold path/to/gold.json \
  --out freeze.json

git add freeze.json
git commit -m "Freeze Phase 3 configuration (freeze-v1)"
git tag freeze-v1
git push --tags
```
*(Replace `F` with whichever arm won in Step 5.)*

---

## Step 7: Score Your Results Locally (Phase 4)
Bring `reads.json` from Kaggle back to your laptop and run `evaluate.py` in `--mode replay` (needs **no GPU** and makes **zero** model calls):

```bash
uv run --no-project python evaluate.py \
  --mode replay \
  --config configs/experiments.yaml \
  --split blind \
  --seed 7301 \
  --out private/eval/blind
```

This writes all 10 report files (`manifest.json`, `predictions.jsonl`, `decisions.jsonl`, `metrics.csv`, `slices.csv`, `paired.csv`, `risk_coverage.svg`, `accuracy_review.svg`, `failures.md`, `resources.json`) into `private/eval/blind/`.

---

## Optional: Running Local OCR or the Review Web UI
- **Local Tesseract OCR**: Download `eng.traineddata` and `hin.traineddata` from [`tessdata_best`](https://github.com/tesseract-ocr/tessdata_best) into `private/tessdata/` (matching the hashes in `configs/scope.yaml`).
- **Local Review Web UI**:
  ```bash
  uv run --no-project python -m uvicorn rowsure.api:create_app --factory --app-dir src --host 127.0.0.1
  ```
  Then open `http://127.0.0.1:8000/docs` in your browser.
