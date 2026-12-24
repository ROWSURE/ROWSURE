# RowSure Phase 2 / Account setup and independent reading

[Phase 2 runbook](README.md) · [CPU access check](../kaggle/access_check.ipynb) · [Private GPU worker](../kaggle/phase2.ipynb)

## Which credential goes where?

| Credential | Where we use it | What a successful check proves |
|---|---|---|
| Hugging Face read token | A private Kaggle secret named `HF_TOKEN` | The notebook can identify the Hugging Face account and fetch the pinned Patram configuration. |
| Kaggle account authorization | The local Kaggle CLI, only for API operations | The CLI can list our own notebooks. This is independent of the notebook’s Hugging Face secret. |

A CPU check does not qualify GPU memory, model weights or model output. Use only the account owner’s own credentials. Never copy keys from a screen recording, place them in a cell or commit them. Keep notebook inputs, outputs and saved versions private.

### 1. Give the account read access

Sign in on the [Patram model page](https://huggingface.co/bharatgenai/Patram1.5-7B). If the site requests agreement or approval, the account owner must review it. Use [Hugging Face settings](https://huggingface.co/settings/tokens) to create a token limited to reading the model where available. Use the minimum permissions required. See [token permissions](https://huggingface.co/docs/hub/security-tokens).

### 2. Verify the token before reserving a GPU

Import [access_check.ipynb](../kaggle/access_check.ipynb) into a private Kaggle notebook. Enable Internet and select no accelerator. In Add-ons → Secrets, add `HF_TOKEN`, paste the Hugging Face token directly into the secret field and enable it for the notebook. Run the check. It should report verified identity and access to the pinned config. It downloads only `config.json` at revision `02bef1fe7f87ee19288aacca852a7314567e3d96`.

If the secret is missing, check its spelling and notebook toggle. If identity fails, check Internet and token validity. If only the download fails, check account approval and model permissions. The probe suppresses exception details. Do not send a token, a key file or a screenshot containing either to anyone.

### 3. Connect the local Kaggle CLI

Use a separate local environment for the clients. The GPU notebook uses a different dependency set.

~~~sh
python -m pip install kaggle==2.2.6 huggingface_hub==2.8.0
python scripts/check_access.py --login
python scripts/check_access.py
~~~

The first check offers the official interactive logins when credentials are missing. The second only checks status. For a new session, use the [Kaggle browser login](https://github.com/Kaggle/kaggle-cli/blob/main/skills/references/auth.md). If using an existing token from [Kaggle API settings](https://www.kaggle.com/settings/api), keep it in the user profile under `.kaggle/access_token`. The older username and key file shown in the recording belongs in `.kaggle/kaggle.json` under the user profile. Use one method. Avoid generating a replacement legacy key if other jobs rely on it. Keep the Kaggle credential out of `HF_TOKEN`.

Local login does not populate Kaggle Secrets. Enable the secret separately in every private notebook that needs it. A manual notebook import can proceed without the local CLI.

## Two independent readers

Use the original 48-page batch first. After creating the packets, run `python scripts/reader_forms.py`. Each offline HTML file embeds the full pages in that reader’s order. Give Reader A only `private/pilot/review/Reader-A.html` and Reader B only `Reader-B.html`. No network connection or Python installation is needed for a reader.

1. Verify the table, semester, row, column and notes. Count tables from the top, body rows below the headings, and amount columns after the row label. Start each count at one.
2. If the printed answer is supported, enter the literal amount and source positions. For instance, the third amount in the second body row of the first table is `1/2/3`. For a shared answer, enter every applicable source, such as `1/2/1, 1/2/2`. Check all plans, including the rightmost one.
3. If there is no supported answer, leave the amount blank. Record relevant visible sources. A missing cell and an unreadable page have different implications for scope.
4. Click **Record and continue** before leaving a page. **Save progress** downloads recorded entries. **Resume** accepts the same reader’s saved progress. When all 48 are recorded, **Export labels** creates the submission.
5. Save the two submissions privately as `A.json` and `B.json` under the matching review folder. An adjudicator must resolve disagreements. Follow the [lock, export, freeze and score steps](README.md#from-private-labels-to-the-first-live-result).

The worker checks for a 48-page export and seal before downloading model weights. We bind the task text, mode, image and ID to the returned run, then check them again before freezing. The digest detects accidental changes. It cannot establish reader independence or authenticate a malicious worker.

## Separate development batch for common amounts

The original pilot asks only for named columns. The supplement contains 24 new pairs with two, three or four plans. Each parent prints equal amounts. Six siblings change another row, six change the last amount, six leave a blank and six add a note changing the last plan’s period. Keep their labels, results and denominators separate.

~~~sh
python generator/common.py
python scripts/phase2.py packets --root private/common-pilot
python scripts/reader_forms.py --root private/common-pilot
python scripts/phase2.py cpu --root private/common-pilot --out private/common-linux
python scripts/pilot_diagnostic.py --root private/common-pilot --out private/common-linux
~~~

Use `--font` with a local TrueType file if Arial is unavailable. Record the font and keep the same PNGs throughout. The diagnostic proposes the first nonblank amount even when another column disagrees. It uses real OCR with injected proposals. It cannot enter the live score. Any model run on these pages needs its own approval, independent labels, lock and call budget.
