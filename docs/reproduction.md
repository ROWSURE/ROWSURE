# Reproduce the published results

The [interactive demo](https://rowsure.github.io/ROWSURE/) uses saved examples. A CPU replay checks stored decisions. A new Patram inference requires separate model access.

## Public CPU replay

Run the following from the repository root in a Python 3.12 virtual environment.

```sh
python -m pip install -r requirements-cpu.lock
python -B scripts/reproduce.py --all
python -B scripts/reproduce.py --split pilot
python -B scripts/reproduce.py --benchmark
python -B scripts/reproduce.py --reads release/post_freeze/phase4-rerun/reads.json
```

The first replay compares 960 Phase 4 status and value pairs with the saved traces, covering eight arms on 120 pages. A match establishes repeatability. Read the S row for the shipped system. The benchmark command tallies saved outcomes. The last command checks the public 20-page subset of the repeated run.

## Fresh inference on a fictional page

Open the [judge notebook](../kaggle/judge_demo.ipynb) on Kaggle. Use [approved model access](kaggle.md), Internet, two Tesla T4 GPUs and FP16. The default fictional example asks for the UG residence charge in Plan C. Inspect the outlined cell and the final decision. The saved reference is ₹57,916 per semester at table 1, row 4, column 3.

## Check the evidence

```sh
python -B -m pytest -q
python -B -m pytest -q post_freeze/candidate post_freeze/multilingual post_freeze/prompt_study
python -B -m ruff check .
python -B scripts/check_claims.py
python -B scripts/check_repository.py
```

See the [replay protocol](../release/replay/README.md) and [claims ledger](../release/claims/06_CLAIMS.csv). The ledger checks published tables and selected numeric text. The prompt study and post-hoc notice analysis have separate evidence in the [results index](README.md).

## Data access

The public replay contains synthetic fixtures and saved evidence. Institutional pages, gold labels, benchmark images and private model returns are excluded. The full Sprint B replay and historical prompt analysis require authorized local inputs. Their public reports provide aggregate outcomes, input hashes and scoring rules.
