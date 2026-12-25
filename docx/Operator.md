# RowSure Phase 2 | Operator’s Kaggle run

I have prepared the 48 pages, offline OCR, validation and scoring. Please use your own approved Patram account for the two steps below. We need no passwords, tokens or model files from you.

## Now · Check access on CPU

1. Extract this setup ZIP locally. In Kaggle, import `access_check.ipynb` as a new **private** notebook. Enable Internet and leave the accelerator off.
2. Under Add-ons → Secrets, enable your existing read-only `HF_TOKEN` for this notebook. Run the check. It verifies identity and requests only the pinned Patram configuration.
3. Tell me whether you see **Verified Hugging Face identity and access to the pinned Patram config.** If it fails, send only the displayed status. Check access to [Patram 1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B) on your own account and check the secret toggle. Please confirm that you can reserve two T4s.

**Stop here until I send a separate file named `worker.zip`.** That file will be ready after two independent readings and adjudication. Reader forms, development pages and example inputs cannot replace it.

## Later · Run once after the label lock

1. Create a **private** Kaggle dataset from just `worker.zip`. Preserve the file name. Automatic unpacking is fine if `manifest.json`, `lock.sha256` and the `pages` folder remain together.
2. Import this pack’s `phase2.ipynb` into a new private notebook. Attach just that private dataset. Enable Internet, **GPU T4 ×2** and your own `HF_TOKEN` for this notebook too. Leave the prompts, model revision and precision unchanged.
3. Run the cells in order once. The notebook checks the input before downloading weights. It runs 48 direct reads (B0) and 48 structured reads (B1, block_json). Allow roughly two hours including setup, subject to Kaggle runtime. Do not launch a second run to save the output.
4. The last cell prints **Saved 96 records** and the fault count. Download `/kaggle/working/RowSure-Results.zip` from the notebook files. Send that ZIP privately to me, together with the fault count and approximate elapsed time. It should contain only `reads.json` and `run.json`. Leave faults intact.
5. Keep notebooks, inputs, logs and outputs private. Please keep the cache until I confirm the return passes validation. No extra prompt variant or common-mode run is requested.

## If anything stops

- If the secret is unavailable, enable it in this notebook and check the CPU notebook first.
- If the input or model-code check fails, stop and send the short error with any identifying or sensitive details removed. Do not change validation or substitute model files.
- If inference stops, preserve `/kaggle/working/worker/cache` privately. In the same session, rerun the inference cell with the same input and settings. In a replacement session restore the cache to that path before resuming. A changed environment can prevent reuse. Check with me before starting over.
- If the final ZIP already exists, download the existing file. If the file appears incomplete, keep the original and contact me. Never share your full working directory.
