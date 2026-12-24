"""Reuse the team's reviewed Phase 1 setup and embed only whitelisted worker sources."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    nb = json.loads((ROOT / "kaggle/phase1.ipynb").read_bytes())
    nb["cells"] = nb["cells"][:2]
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
from rowsure.pilot import infer  # noqa: E402
"""
    for src in [
        bootstrap,
        "print(infer(jobs,Path('/kaggle/working/worker'),snapshot,block='block_json'))\n",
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
                "Use the approved dual T4 runtime and HF_TOKEN secret. Attach only the private, label-free worker export after adjudication. Keep output private. Restore a prior cache to /kaggle/working/worker/cache before resuming.",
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
    (ROOT / "kaggle/phase2.ipynb").write_text(json.dumps(build(), indent=1) + "\n", encoding="utf8")
