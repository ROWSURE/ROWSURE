"""Package only public, tracked files and verify the resulting archives."""

import csv
import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from build_demo import FIELDS, digest, metrics
from check_claims import LEDGER, check

DEST = Path("private/submission_zips")
PUBLIC = ("release/phase4/", "release/replay/", "release/post_freeze/", "release/figures/")
SENSITIVE = re.compile(
    rb"hf_[a-z0-9]{25,}|gh[pousr]_[a-z0-9]{25,}|github_pat_[\w]{25,}|"
    rb"\b(?:ak|as)-[a-z0-9_-]{20,}|[a-z]:[\\/]+(?:users|rowsure)[\\/]|"
    rb"/(?:home|users)/(?!(?:pyodide)(?:/|\b))[\w.-]+/|[\w.+-]+@[\w.-]+\.[a-z]{2,}|"
    rb"-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY|\"key\"\s*:\s*\"[a-f0-9]{32}\"|"
    rb"data:image/[\w.+-]+;base64,[A-Za-z0-9+/]{16}|iVBORw0KGgo[A-Za-z0-9+/]{40}",
    re.I,
)


def git(*args):
    return subprocess.check_output(["git", *args]).decode().strip()


def approved_images():
    # Fixed public synthetic assets, charts, and generated test fixtures only.
    tree = Path("submission/public-images.sha256").read_text(encoding="utf8")
    approved = {}
    for line in tree.splitlines():
        sha, name = line.split("  ", 1)
        if name.endswith(".png") and name.startswith(PUBLIC + ("fixtures/",)):
            approved[name] = sha
    return approved


def scan(name, data, approved):
    suffix = Path(name).suffix.lower()
    check(
        not name.startswith(("private/", ".git/", "scratch/"))
        and Path(name).name not in (".env", "kaggle.json")
        and suffix
        not in {
            ".bin",
            ".pt",
            ".pth",
            ".ckpt",
            ".safetensors",
            ".gguf",
            ".traineddata",
            ".zip",
            ".jpg",
            ".jpeg",
            ".tif",
            ".tiff",
            ".webp",
            ".bmp",
            ".gif",
        },
        name,
    )
    if suffix == ".png":
        check(name in approved or name.startswith("site/pages/"), name)
        origin = (
            name
            if name in approved
            else next(
                (p for p in approved if Path(p).name == Path(name).name and p.startswith(PUBLIC)),
                None,
            )
        )
        check(origin and digest(data) == approved[origin], "unapproved image " + name)
    elif suffix == ".pdf":
        check(
            name
            in (
                "fixtures/encrypted-empty-password.pdf",
                "fixtures/encrypted-locked.pdf",
                "WRITEUP.pdf",
                "00_WRITEUP.pdf",
            ),
            name,
        )
    else:
        check(not SENSITIVE.search(name.encode() + b"\n" + data), "sensitive content " + name)


def results():
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["dataset", "arm", "requests", *FIELDS])
    for split, group in metrics().items():
        for arm, values in group.items():
            writer.writerow([split, arm, sum(values), *values])
    return buf.getvalue().encode()


def build(filename, content):
    path = DEST / filename
    with zipfile.ZipFile(path, "w") as z:
        for name, data in sorted(content.items()):
            z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(path) as z:
        check(z.testzip() is None and z.namelist() == sorted(content), filename)
        for name in content:
            check(digest(z.read(name)) == digest(content[name]), name)
    print(f"{filename}: {path.stat().st_size:,} bytes, {len(content)} files")
    return path.stat().st_size


def main():
    subprocess.run([sys.executable, "-B", "scripts/check_claims.py"], check=True)
    approved = approved_images()
    source = {}
    for name in git("ls-files", "-z").strip("\0").split("\0"):
        if name.endswith(".docx"):
            continue  # Legacy word processor metadata and embedded media.
        check(not Path(name).is_symlink(), name)
        source[name] = Path(name).read_bytes()
        scan(name, source[name], approved)
    audit = {k: v for k, v in source.items() if k.startswith(PUBLIC)}
    for k in ("freeze.json", "REPORT.md"):
        audit[k] = source[k]
    audit["01_RESULTS.csv"] = results()
    audit["06_CLAIMS.csv"] = source[LEDGER.as_posix()]
    audit["LICENCES.csv"] = source["configs/licences.csv"]
    if "WRITEUP.pdf" in source:
        audit["00_WRITEUP.pdf"] = source["WRITEUP.pdf"]
    DEST.mkdir(parents=True, exist_ok=True)
    print("PASS: credential, personal path, email and approved image checks")
    check(build("RowSure-Source.zip", source) < 50_000_000, "source size")
    build("RowSure-Audit-Bundle.zip", audit)


if __name__ == "__main__":
    main()
