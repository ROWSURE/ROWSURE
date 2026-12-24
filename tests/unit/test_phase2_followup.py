"""No network, credentials or GPU required."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from rowsure.metrics import gate
from rowsure.pilot import check_sources
from rowsure.runner import digest
from scripts.build_phase2_notebook import build, access_notebook
from scripts.reader_forms import create


def test_physical_source_counts():
    one = "p/t1/r1/c1"
    two = "p/t1/r1/c2"
    check_sources("specific", [one])
    check_sources("common", [one, two])
    for bad in [[], [one], [one, one], [one, "p/t2/r1/c2"], [one, "p/t1/r2/c2"]]:
        with pytest.raises(ValueError):
            check_sources("common", bad)
    with pytest.raises(ValueError):
        check_sources("specific", [one, two])


def test_common_promotion_needs_sources():
    ledger = []
    for i in range(3):
        base = dict(parent=i, mode="common", status="REVIEW", complete=True, correct=False)
        ledger.append(
            dict(
                B1=base | dict(status="ACCEPT"),
                U=base,
                I=base,
                F=base | dict(status="ACCEPT", correct=True, source_ok=True),
            )
        )
    assert gate(ledger, traps_passed=True)["common"] == "advance"
    ledger[-1]["F"]["source_ok"] = False
    report = gate(ledger, traps_passed=True)
    assert (report["common"], report["common_parents"], report["unsafe_accepts"]) == ("hold", 2, 1)


def test_private_form_rejects_prefill_and_changed_pages(tmp_path):
    review = tmp_path / "review"
    review.mkdir()
    row = dict(
        id="test",
        page_hash=digest(b"pixels"),
        table="</script>",
        row="Rent",
        column="Plan A",
        mode="specific",
        answerable=None,
        complete=None,
        sources=[],
        value=None,
    )

    def packet(task):
        with ZipFile(review / "A.zip", "w") as z:
            z.writestr("labels.json", json.dumps([task]))
            z.writestr("pages/test.png", b"pixels")

    packet(row)
    form = create(tmp_path, "A").read_text(encoding="utf8")
    assert form.count("</script>") == 1 and "__BATCH__" not in form
    assert "data:image/png;base64," in form
    for change in [dict(value="100"), dict(page_hash="x"), dict(gold=1)]:
        packet(row | change)
        with pytest.raises(ValueError):
            create(tmp_path, "A")


@pytest.mark.parametrize("fault", ["secret", "identity", "download", None])
def test_access_probe(monkeypatch, capsys, fault):
    nb = access_notebook()
    assert nb == json.loads(Path("kaggle/access_check.ipynb").read_bytes())
    calls = []
    sentinel = "SENSITIVE_TEST_VALUE"

    def simulate(stage):
        calls.append(stage)
        if stage == fault:
            raise RuntimeError(sentinel)

    def secret(key):
        assert key == "HF_TOKEN"
        simulate("secret")
        return sentinel

    def check(token):
        assert token == sentinel
        simulate("identity")

    def fetch(repo, filename, **kwargs):
        assert repo == "bharatgenai/Patram1.5-7B" and filename == "config.json"
        assert kwargs["token"] == sentinel and kwargs["force_download"] is True
        assert kwargs["revision"] == "02bef1fe7f87ee19288aacca852a7314567e3d96"
        simulate("download")

    monkeypatch.setitem(
        sys.modules,
        "kaggle_secrets",
        SimpleNamespace(UserSecretsClient=lambda: SimpleNamespace(get_secret=secret)),
    )
    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        SimpleNamespace(HfApi=lambda: SimpleNamespace(whoami=check), hf_hub_download=fetch),
    )
    scope = {}
    exec("".join(nb["cells"][1]["source"]), scope)
    result = capsys.readouterr()
    assert sentinel not in result.out + result.err and "token" not in scope
    assert ("Verified" in result.out) == (fault is None)
    assert calls[-1] == (fault or "download")
    cells = ["".join(c["source"]) for c in build()["cells"]]
    assert next(i for i, s in enumerate(cells) if "verify_worker(jobs)" in s) < next(
        i for i, s in enumerate(cells) if "snapshot = fetch_snapshot()" in s
    )
