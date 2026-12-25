from pathlib import Path
from zipfile import ZipFile
import json
import pytest
from PIL import Image
from rowsure.runner import digest, encode
from rowsure import pilot
from rowsure.metrics import score, freeze
from rowsure.fakes import load_case
from scripts.check_splits import validate
from scripts import handoff
from rowsure.patram import REVISION
from scripts.build_phase2_notebook import RETURN


def test_toy_packet_chain(tmp_path):
    # Entirely fabricated 48-page batch for exercising validation. No inference.
    (tmp_path / "pages").mkdir()
    manifest = []
    labels = []
    reads = []
    ocr = {}
    for i in range(48):
        uid = f"x{i}"
        path = tmp_path / "pages" / f"{uid}.png"
        Image.new("L", (900, 300), i).save(path)
        sha = digest(path.read_bytes())
        task = dict(id=uid, page_hash=sha, row="Seat rent", column="Plan B", mode="specific")
        manifest.append(task | dict(parent_id=str(i // 2), table_title="Fictional UG hostel fee"))
        labels.append(
            task
            | dict(
                table="Fictional UG hostel fee",
                answerable=True,
                value="12000",
                complete=True,
                sources=[f"{uid}/t1/r1/c2"],
            )
        )
        case = load_case("specific")
        for arm in ("B0", "B1"):
            reads.append(
                case["read"]
                | dict(run_id="pilot-v1", page_hash=sha, arm=arm, request_id=uid, origin="injected")
            )
        ocr[uid] = dict(
            witness=case["witness"]
            | dict(raw_text="UG INR semester", page_hash=sha, run_id="pilot-v1"),
            seconds=0.1,
        )
    (tmp_path / "manifest.json").write_bytes(encode(manifest))
    review = pilot.packets(tmp_path)
    with ZipFile(review / "A.zip") as z:
        assert set(z.namelist()) == {"labels.json", "README.txt"} | {
            f"pages/x{i}.png" for i in range(48)
        }
        assert all(t["value"] is None for t in json.loads(z.read("labels.json")))
    a, b = review / "A.json", review / "B.json"
    a.write_bytes(encode(labels))
    b.write_bytes(encode(labels[1:]))
    with pytest.raises(ValueError):
        pilot.lock(tmp_path, a, b)
    b.write_bytes(encode([labels[0] | {"value": "11000"}] + labels[1:]))
    with pytest.raises(ValueError):
        pilot.lock(tmp_path, a, b)
    witness = tmp_path / "witnesses.json"
    witness.write_bytes(encode(ocr))
    with pytest.raises(ValueError, match="Adjudicate"):
        handoff.prepare(tmp_path, witness)
    assert [c["id"] for c in json.loads((review / "disputes.json").read_bytes())] == ["x0"]
    assert not (review / "worker.zip").exists()
    fix = review / "resolved.json"
    fix.write_bytes(encode(labels[:1]))
    packet = handoff.prepare(tmp_path, witness)
    assert handoff.prepare(tmp_path, witness) == packet
    seal = digest((review / "locked.json").read_bytes())
    with ZipFile(review / "worker.zip") as z:
        assert all(
            name.startswith("pages/") or name in ["manifest.json", "lock.sha256"]
            for name in z.namelist()
        )
        assert "parent_id" not in z.read("manifest.json").decode()
        extracted = tmp_path / "extracted"
        z.extractall(extracted)
        assert pilot.verify_worker(extracted) == (pilot.worker_hash(tmp_path), seal)
        task_file = extracted / "manifest.json"
        changed = json.loads(task_file.read_bytes())
        changed[0]["column"] = "Plan A"
        task_file.write_bytes(encode(changed))
        assert pilot.worker_hash(extracted) != pilot.worker_hash(tmp_path)
    with pytest.raises(FileExistsError):
        pilot.lock(tmp_path, a, b, fix)

    def write_run(rows):
        raw = encode(rows)
        (tmp_path / "reads.json").write_bytes(raw)
        (tmp_path / "run.json").write_bytes(
            encode(
                dict(
                    reads=digest(raw),
                    settings=dict(seal=seal, tasks_hash=pilot.worker_hash(tmp_path)),
                )
            )
        )

    witness = tmp_path / "witnesses.json"
    witness.write_bytes(encode(ocr))
    for bad in [reads[:-1], reads + [reads[0]], reads]:
        write_run(bad)
        with pytest.raises(ValueError):
            freeze(tmp_path, tmp_path, witness, tmp_path)
    # Simulate a complete worker response only inside this temporary unit test.
    write_run([r | dict(origin="model") for r in reads])
    run_path = tmp_path / "run.json"
    original = run_path.read_bytes()
    changed = json.loads(original)
    changed["settings"]["tasks_hash"] = pilot.worker_hash(extracted)
    run_path.write_bytes(encode(changed))
    with pytest.raises(ValueError, match="worker tasks"):
        freeze(tmp_path, tmp_path, witness, tmp_path)
    run_path.write_bytes(original)
    freeze(tmp_path, tmp_path, witness, tmp_path)
    report = score(tmp_path, tmp_path)
    assert report["gate"]["inventory"] == "inconclusive" and report["gate"]["common"] == "hold"
    assert report["arms"]["F"]["accepted"] == 48 and report["arms"]["F"]["joint_correct"] == 48
    # Synthetic return uses the actual Kaggle packaging cell and a temporary output root.
    settings = dict(
        seal=seal,
        tasks_hash=pilot.worker_hash(tmp_path),
        revision=REVISION,
        sample=False,
        precision="fp16",
        devices=["Tesla T4", "Tesla T4"],
    )

    def archive(name, values, options):
        folder = tmp_path / name
        folder.mkdir()
        raw = encode(values)
        (folder / "reads.json").write_bytes(raw)
        (folder / "run.json").write_bytes(
            encode(dict(block="block_json", settings=options, reads=digest(raw)))
        )
        dst = folder / "result.zip"
        cell = RETURN.replace('Path("/kaggle/working/worker")', "folder").replace(
            'Path("/kaggle/working/RowSure-Results.zip")', "dst"
        )
        exec(cell, {"folder": folder, "dst": dst})
        return dst

    valid = [
        v
        | dict(
            origin="model",
            prompt_id="direct" if v["arm"] == "B0" else "block_json",
            raw_text="12000",
        )
        for v in reads
    ]
    destination = tmp_path / "pilot-evaluation"
    for name, values, options in [
        ("wrong_seal", valid, settings | dict(seal="x")),
        ("bad_device", valid, settings | dict(devices=[])),
        ("duplicate", valid[:-1] + valid[:1], settings),
        ("injected", valid[:-1] + [valid[-1] | dict(origin="injected")], settings),
        ("wrong_prompt", valid[:-1] + [valid[-1] | dict(prompt_id="block_table")], settings),
        ("missing_raw", valid[:-1] + [valid[-1] | dict(raw_text=None)], settings),
    ]:
        with pytest.raises(ValueError):
            handoff.collect(tmp_path, witness, archive(name, values, options), destination)
        assert not destination.exists()
    result = archive("mock", valid, settings)
    handoff.collect(tmp_path, witness, result, destination)
    assert "47/48" in (destination / "P4.md").read_text(encoding="utf8")
    assert len(json.loads((destination / "ledger.json").read_bytes())) == 48
    with pytest.raises(FileExistsError):
        handoff.collect(tmp_path, witness, result, destination)
    with ZipFile(result, "a") as archive_file:
        archive_file.writestr("labels.json", "[]")
    with pytest.raises(ValueError, match="Return only"):
        handoff.collect(tmp_path, witness, result, tmp_path / "should_not_exist")
    with pytest.raises(FileExistsError):
        freeze(tmp_path, tmp_path, witness, tmp_path)
    (tmp_path / "predictions.json").write_text("[]")
    with pytest.raises(ValueError):
        score(tmp_path, tmp_path)


def test_split():
    row = dict(
        page=1,
        sha256="1" * 64,
        split="calibration",
        institution="A",
        parent="P",
        template="T",
        near_duplicate="D",
        may_process=True,
        cloud=False,
        publish=False,
    )
    assert validate([row]) == {"calibration": 1}
    for change in [
        dict(cloud=True, may_use_on_cloud=False),
        dict(publish=True, may_redistribute=False),
        dict(may_process=False),
    ]:
        with pytest.raises(ValueError):
            validate([row | change])
    with pytest.raises(ValueError):
        validate([row, row | dict(split="blind", page=2)])


def test_worker_notebook():
    from scripts.build_phase2_notebook import build

    expected = build()
    assert expected == json.loads(Path("kaggle/phase2.ipynb").read_bytes())
    for cell in expected["cells"]:
        if cell["cell_type"] == "code":
            compile("".join(cell["source"]), "worker", "exec")


def test_pack_contents(tmp_path):
    pack = tmp_path / "Operator.zip"
    handoff.make_pack(pack)
    with ZipFile(pack) as z:
        assert sorted(z.namelist()) == ["START-HERE.md", "access_check.ipynb", "phase2.ipynb"]
    with pytest.raises(FileExistsError):
        handoff.make_pack(pack)
