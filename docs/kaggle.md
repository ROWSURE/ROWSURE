# Kaggle access and historical pilot

For the current RowSure demonstration, use `kaggle/judge_demo.ipynb` from the repository. The setup archive with `access_check.ipynb` and `phase2.ipynb` supports the earlier development experiment.

## Check model access

Use an account with access to [Patram 1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B). Import `access_check.ipynb` into a private Kaggle notebook with Internet enabled and no accelerator. Enable a read-only `HF_TOKEN` through Kaggle Secrets. The notebook checks access to the pinned configuration. Keep credentials out of notebook cells and logs.

## Run a locked Phase 2 batch

1. The historical run requires an authorized `worker.zip`. Keep the label files separate. Attach the archive as a private Kaggle dataset with `manifest.json`, `lock.sha256` and `pages/` together.
2. Import `phase2.ipynb` into a private notebook, enable Internet and the secret, and select two Tesla T4 GPUs. Keep the pinned model, prompts and FP16 settings.
3. Run the cells in order. The notebook validates the input and produces a direct and structured read for each of 48 pages. Preserve all faults in the 96 records.
4. Download `RowSure-Results.zip` from the working directory. It contains `reads.json` and `run.json`. Keep the archive, cache and execution logs private.

If validation fails, inspect the input and model revision before retrying. For an interrupted run, preserve the worker cache and resume with unchanged settings. Download an existing completed output instead of rerunning inference.
