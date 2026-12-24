"""Build kaggle/prompt_test.ipynb. The private dataset carries the code, so no branch must be pushed."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_phase3_notebooks import ROOT, SNAPSHOT, _code, _md, _nb  # noqa: E402

SETUP = """
import os
import shutil
import subprocess
import sys
from pathlib import Path

import torch

if torch.cuda.device_count() != 2 or any("T4" not in torch.cuda.get_device_name(i) for i in range(2)):
    raise RuntimeError("Select GPU T4 x2 in the notebook settings.")
found = [p.parent for p in Path("/kaggle/input").rglob("tasks.json") if (p.parent / "code/COMMIT").is_file()]
if len(found) != 1:
    raise RuntimeError("Attach only the RowSure prompt test dataset.")
worker = found[0]
repo = Path("/kaggle/working/rowsure-code")
shutil.copytree(worker / "code", repo, dirs_exist_ok=True)
code_commit = (repo / "COMMIT").read_text().strip()
OUT_DIR = Path("/kaggle/working/prompt_test")
OUT_DIR.mkdir(exist_ok=True)
os.chdir(repo)
sys.path.insert(0, str(repo / "src"))
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements-gpu.lock",
                       "pydantic==2.14.4", "pillow==12.3.0"])
"""

RUN = """
from rowsure import prompt_test
from rowsure.runner import digest, encode

snapshot, hashes = model_snapshot()
processor, model = load(str(snapshot), precision="fp16")
settings = dict(precision="fp16", revision=REVISION, commit=code_commit,
                model_hash=digest(encode(hashes)), python=sys.version.split()[0],
                devices=[torch.cuda.get_device_name(i) for i in range(2)],
                torch=str(torch.__version__), cuda=torch.version.cuda)
prompt_test.run(worker, OUT_DIR, processor, model, settings)
"""

PACKAGE = """
from zipfile import ZIP_DEFLATED, ZipFile

RESULTS = Path("/kaggle/working/RowSure-Prompt-Results.zip")

def package():
    with ZipFile(RESULTS, "w", ZIP_DEFLATED) as z:
        for path in sorted(OUT_DIR.glob("*.json")):
            z.write(path, path.name)
    print(f"Saved {RESULTS.name}: {', '.join(sorted(p.name for p in OUT_DIR.glob('*.json')))}")

package()
"""

OCR = """
import urllib.request

# OCR gets its own packages and process. A failure here cannot lose the saved reads.
try:
    expected = "8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba"
    tessdata = Path("/kaggle/temp/tessdata")
    tessdata.mkdir(parents=True, exist_ok=True)
    url = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/eng.traineddata"
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read()
    if digest(data) != expected:
        raise ValueError("Unexpected OCR data hash")
    (tessdata / "eng.traineddata").write_bytes(data)
    packages = "/kaggle/temp/ocr-packages"
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--target", packages,
                           "tesserocr==2.13.0", "opencv-python-headless==4.14.0.94", "numpy==2.5.5",
                           "pydantic==2.14.4", "pillow==12.3.0"])
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([packages, str(repo / "src")]))
    subprocess.check_call([sys.executable, "-m", "rowsure.prompt_test", str(worker), str(OUT_DIR),
                           str(tessdata)], env=env)
    package()
except Exception as exc:
    print(f"OCR did not finish ({type(exc).__name__}: {exc}). Send the results ZIP anyway.")
"""


def notebook():
    return _nb([
        _md(["# RowSure · B1 prompt test\n",
             "Private notebook. GPU T4 x2, internet on, `HF_TOKEN` enabled, prompt test dataset attached. ",
             "Use **Save Version → Save & Run All**, then download `RowSure-Prompt-Results.zip`."]),
        _code(SETUP), _code(SNAPSHOT), _code(RUN), _code(PACKAGE), _code(OCR),
    ])


if __name__ == "__main__":
    (ROOT / "kaggle/prompt_test.ipynb").write_bytes((json.dumps(notebook(), indent=2) + "\n").encode())
    print("Built kaggle/prompt_test.ipynb")
