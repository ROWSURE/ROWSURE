"""Reuse the team's reviewed Phase 1 setup and embed only whitelisted worker sources."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


ACCESS = """from kaggle_secrets import UserSecretsClient
from huggingface_hub import HfApi, hf_hub_download


def check_access():
    try:
        token = UserSecretsClient().get_secret("HF_TOKEN")
        if not token or not token.strip():
            return "Enable HF_TOKEN for this private notebook in Add-ons / Secrets."
    except Exception:
        return "Enable HF_TOKEN for this private notebook in Add-ons / Secrets."
    try:
        HfApi().whoami(token=token)
    except Exception:
        return "Check internet and the Hugging Face credential."
    try:
        hf_hub_download("bharatgenai/Patram1.5-7B", "config.json",
                        revision="02bef1fe7f87ee19288aacca852a7314567e3d96",
                        token=token, force_download=True, cache_dir="/kaggle/temp/rowsure-check")
    except Exception:
        return "Signed in. Check Patram approval, token scope and internet."
    return "Verified Hugging Face identity and access to the pinned Patram config."


print(check_access())
"""


def access_notebook():
    return dict(
        nbformat=4,
        nbformat_minor=4,
        metadata={
            "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}
        },
        cells=[
            dict(
                cell_type="markdown",
                metadata={},
                source=[
                    "# RowSure / Check Patram access on CPU\\n",
                    "Use a private Kaggle notebook with internet, no accelerator and HF_TOKEN enabled. This checks only identity and config access. No images, model weights or Kaggle API keys are needed.",
                ],
            ),
            dict(
                cell_type="code",
                execution_count=None,
                metadata={},
                outputs=[],
                source=ACCESS.splitlines(keepends=True),
            ),
        ],
    )


RETURN = """from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import json
from rowsure.runner import digest


def save_result(folder, destination):
    run = (folder / "run.json").read_bytes()
    raw = (folder / "reads.json").read_bytes()
    rows = json.loads(raw)
    if len(rows) != 96 or digest(raw) != json.loads(run)["reads"]:
        raise ValueError("Incomplete or changed model records")
    with ZipFile(destination, "x", ZIP_DEFLATED) as archive:
        archive.writestr("reads.json", raw)
        archive.writestr("run.json", run)
    print("Saved 96 records. Faults retained", sum(bool(r.get("fault")) for r in rows))
    print("Return only", destination)


save_result(Path("/kaggle/working/worker"), Path("/kaggle/working/RowSure-Results.zip"))
"""


def build():
    nb = json.loads((ROOT / "kaggle/phase1.ipynb").read_bytes())
    # Reuse the qualified two-T4 loader for the embedded worker only.
    adapter = next("".join(c["source"]) for c in nb["cells"]
                   if "def load(snapshot):" in "".join(c["source"]))
    loader = adapter[adapter.index("def load(snapshot):"):adapter.index("def prepare(")]
    nb["cells"] = nb["cells"][:1]
    download = """from huggingface_hub import snapshot_download
from kaggle_secrets import UserSecretsClient


def fetch_snapshot():
    try:
        token = UserSecretsClient().get_secret("HF_TOKEN")
        if token and token.strip():
            return Path(snapshot_download("bharatgenai/Patram1.5-7B",
                revision="02bef1fe7f87ee19288aacca852a7314567e3d96",
                token=token, local_dir="/kaggle/temp/rowsure-patram"))
    except Exception:
        pass
    raise RuntimeError("Run access_check.ipynb first. Check Secrets, approval, internet and disk.")


snapshot = fetch_snapshot()
os.environ.pop("HF_TOKEN", None)
os.environ["HF_HUB_OFFLINE"] = "1"
"""

    files = [
        "src/rowsure/" + name + ".py"
        for name in (
            "__init__",
            "pilot",
            "reader",
            "contracts",
            "runner",
            "patram",
            "adapters",
            "amounts",
        )
    ]
    files += ["prompts/" + name + ".txt" for name in ("direct", "block_json", "block_table")]
    files += ["kaggle/reviewed_code_hashes.json"]
    inputs = {name: (ROOT / name).read_text(encoding="utf8") for name in files}
    module = inputs["src/rowsure/patram.py"]
    inputs["src/rowsure/patram.py"] = (
        module[:module.index("def load(")] + loader + module[module.index("def prepare("):]
    )
    compile(inputs["src/rowsure/patram.py"], "patram.py", "exec")
    bootstrap = """from pathlib import Path
import os
import zipfile
import sys
root=Path('/kaggle/working/rowsure-worker')
root.mkdir(exist_ok=True)
os.chdir(root)
sys.path.insert(0,str(root/'src'))
"""
    bootstrap += f"sources={inputs!r}\n"
    bootstrap += """for name,contents in sources.items():
    path=Path(name)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(contents,encoding='utf8')
base=Path('/kaggle/input')
archives=list(base.rglob('worker.zip'))
if archives:
    assert len(archives)==1
    with zipfile.ZipFile(archives[0]) as z:
        for name in z.namelist():
            assert name in ('manifest.json','lock.sha256') or (Path(name).parent==Path('pages') and Path(name).stem.isalnum() and name.endswith('.png'))
        z.extractall('jobs')
    jobs=Path('jobs')
else:
    seals=list(base.rglob('lock.sha256'))
    assert len(seals)==1, 'Attach exactly one private worker bundle.'
    jobs=seals[0].parent
from rowsure.pilot import infer, verify_worker  # noqa: E402
verify_worker(jobs)
"""
    for src in [
        bootstrap,
        download,
        "print(infer(jobs,Path('/kaggle/working/worker'),snapshot,block='block_json'))\n",
        RETURN,
    ]:
        compile(src, "worker", "exec")
        nb["cells"].append(
            dict(
                cell_type="code",
                source=src.splitlines(keepends=True),
                execution_count=None,
                metadata={},
                outputs=[],
            )
        )
    nb["cells"].insert(
        0,
        dict(
            cell_type="markdown",
            metadata={},
            source=[
                "# RowSure Phase 2 private pilot\n",
                "Use the approved dual T4 runtime and HF_TOKEN secret. Attach only the private, label-free worker export after adjudication. Keep output private. Restore a prior cache to /kaggle/working/worker/cache before resuming. Return only RowSure-Results.zip from the last cell.",
            ],
        ),
    )
    # Installation must precede importing the runtime in the qualified setup cell.
    setup = nb["cells"][1]
    setup["source"] = (
        "".join(setup["source"])
        .replace("import subprocess, sys", "import subprocess\nimport sys")
        .replace("import torch\n", "import torch  # noqa: E402\n")
        .splitlines(keepends=True)
    )
    return nb


if __name__ == "__main__":
    (ROOT / "kaggle/access_check.ipynb").write_text(
        json.dumps(access_notebook(), indent=1) + "\n", encoding="utf8"
    )
    (ROOT / "kaggle/phase2.ipynb").write_text(json.dumps(build(), indent=1) + "\n", encoding="utf8")
