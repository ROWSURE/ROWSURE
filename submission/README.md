# Submission packaging

Use Python 3.12 with the CPU lock installed and the freeze-v1-r2 tag fetched. From the repository root run

```sh
python -B scripts/build_demo.py
python -B scripts/check_claims.py
python -m http.server 8000 --directory site
```

Open the local server. The story works without scripts. Tamper mode downloads Pyodide and Pydantic on demand, checks the frozen Python hashes and runs S using a saved witness. It imports only the overlap predicate from the layout module. The browser never runs Patram. Offline custom amounts show the matching or mismatching preset as an illustration. Preview uses native TextDetector when available and supports pasted text.

Review changes to evidence before using the claims checker's explicit `--write` option. The ledger includes numeric prose checksums to catch changes outside the result tables. Run pytest separately to verify the collected tests pass.

After staging the intended files, run `python -B scripts/build_submission_zips.py`. The builder reads tracked files from the working tree, checks public images against the [approved inventory](public-images.sha256) and writes both ZIPs under the ignored private submission_zips folder. It includes [the write-up](../WRITEUP.pdf) as `WRITEUP.pdf` in the source archive and `00_WRITEUP.pdf` in the audit bundle.

Enable GitHub Actions as the Pages source. A push to main publishes the checked static directory. The workflow also supports manual dispatch from main.
