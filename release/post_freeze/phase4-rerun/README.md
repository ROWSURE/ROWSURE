# Phase 4 reproduction run on unsealed pages

Kaggle returned all 120 previously evaluated pages. The public files contain the first 20 in task order, with a derived subset hash and the original run metadata nested in run.json. This is a repeatability check on known pages.

All 40 raw response texts and 160 full decisions matched. The full return also matched on 240 texts and 960 decisions. Timing and token probabilities are outside the text comparison. Run `python -B scripts/reproduce.py --reads release/post_freeze/phase4-rerun/reads.json` to replay the subset.
