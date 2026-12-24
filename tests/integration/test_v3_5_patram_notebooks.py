"""Integration and unit tests for v3.5: BF16/FP16 Patram, PatramReader, parity, and notebooks."""
import ast
import json
import sys
import types
from pathlib import Path

import pytest

from rowsure.contracts import Decision
from rowsure.fault_inject import make_clean_case
from rowsure.metrics import compare_precision_decisions
from rowsure.pipeline import Pipeline, ingest_and_run
from rowsure.reader import PatramReader
from rowsure.reconcile import RealReconciler
from scripts.build_phase3_notebooks import judge_demo_notebook, run_shard_notebook

ROOT = Path(__file__).resolve().parents[2]


def test_v3_5_patram_load_fp16_and_bf16_mocked(monkeypatch):
    from rowsure import patram

    loaded_dtypes = []

    class _FakeModel:
        hf_device_map = {"layer.0": "cuda:0", "layer.1": "cuda:1"}

        def eval(self):
            return self

        def requires_grad_(self, flag):
            return self

    class _FakeAutoModel:
        @staticmethod
        def from_pretrained(snapshot, **kwargs):
            loaded_dtypes.append(kwargs["torch_dtype"])
            return _FakeModel()

    class _FakeAutoProc:
        @staticmethod
        def from_pretrained(snapshot, **kwargs):
            return object()

    fake_torch = types.ModuleType("torch")
    fake_torch.float16 = "fp16_dtype"
    fake_torch.bfloat16 = "bf16_dtype"
    fake_cuda = types.SimpleNamespace(
        device_count=lambda: 1,
        get_device_name=lambda i: "NVIDIA A100-SXM4-40GB",
    )
    fake_torch.cuda = fake_cuda
    fake_tf = types.ModuleType("transformers")
    fake_tf.AutoModelForImageTextToText = _FakeAutoModel
    fake_tf.AutoProcessor = _FakeAutoProc

    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "transformers", fake_tf)

    # BF16 succeeds on 1 GPU
    patram.load("snap", precision="bf16")
    assert loaded_dtypes[-1] == "bf16_dtype"

    # FP16 rejects 1 non-T4 GPU
    with pytest.raises(RuntimeError, match="two visible T4"):
        patram.load("snap", precision="fp16")


def test_v3_5_patram_reader_pipeline_end_to_end(tmp_path):
    from PIL import Image

    img_path = tmp_path / "page.png"
    Image.new("RGB", (800, 600), "white").save(img_path)
    q, _, _, w, base_val, col_val, _ = make_clean_case(0, mode="specific")

    valid_json = json.dumps(
        {
            "status": "ok",
            "title": "BTech Fee Structure",
            "row": "Tuition Fee",
            "column": "Plan A",
            "basis": "semester",
            "currency": "INR",
            "primary": base_val,
            "cells": [
                {"column": "Plan A", "raw": base_val, "note": None, "header_path": ["Plan A"]},
                {"column": "Plan B", "raw": col_val, "note": None, "header_path": ["Plan B"]},
            ],
        }
    )

    def fake_ask_ok(processor, model, image, prompt, cap):
        return {
            "raw_text": valid_json,
            "hit_cap": False,
            "n_in_tokens": 100,
            "n_out_tokens": 20,
            "elapsed_seconds": 0.5,
            "token_scores": [],
            "fault": None,
        }

    class _W:
        def extract(self, page, lang="en"):
            return w.model_copy(
                update={"run_id": page.run_id, "page_hash": page.page_hash, "arm": page.arm}
            )

    pipe_ok = Pipeline(
        PatramReader(None, None, ask_fn=fake_ask_ok),
        _W(),
        RealReconciler(),
        {"allow_common": True},
    )
    dec_ok = ingest_and_run(img_path.read_bytes(), 0, q, pipe_ok, "F", output_dir=tmp_path)
    assert dec_ok.status == "ACCEPT"
    assert dec_ok.value == base_val

    def fake_ask_cap(processor, model, image, prompt, cap):
        return {
            "raw_text": "120",
            "hit_cap": True,
            "n_in_tokens": 100,
            "n_out_tokens": cap,
            "elapsed_seconds": 1.0,
            "token_scores": [],
            "fault": "TOKEN_CAP",
        }

    pipe_cap = Pipeline(
        PatramReader(None, None, ask_fn=fake_ask_cap),
        _W(),
        RealReconciler(),
        {"allow_common": True},
    )
    dec_cap = ingest_and_run(img_path.read_bytes(), 0, q, pipe_cap, "F", output_dir=tmp_path)
    assert dec_cap.status == "REVIEW"
    assert dec_cap.reasons == ["FAULT"]


def test_v3_5_compare_precision_decisions():
    def dec(i, status="ACCEPT", val="12000"):
        return Decision(
            run_id="r",
            page_hash="a" * 64,
            arm="F",
            request_id=f"q-{i}",
            status=status,
            value=val if status == "ACCEPT" else None,
            reasons=["BOUND"],
            sources=["p/t1/r1/c1"] if status == "ACCEPT" else [],
        )

    fp16 = [dec(i) for i in range(24)]
    bf16_one_diff = [dec(0, status="REVIEW")] + [dec(i) for i in range(1, 24)]
    bf16_two_diff = [dec(0, status="REVIEW"), dec(1, status="REVIEW")] + [dec(i) for i in range(2, 24)]

    assert compare_precision_decisions(fp16, fp16)["passed"] is True
    res1 = compare_precision_decisions(fp16, bf16_one_diff)
    assert res1["diffs"] == 1 and res1["passed"] is True
    res2 = compare_precision_decisions(fp16, bf16_two_diff)
    assert res2["diffs"] == 2 and res2["passed"] is False


def test_v3_5_phase3_notebooks_match_builder_and_compile():
    expected = {
        "run_shard.ipynb": run_shard_notebook(),
        "judge_demo.ipynb": judge_demo_notebook(),
    }
    for name, expected_nb in expected.items():
        raw = json.loads((ROOT / "kaggle" / name).read_text(encoding="utf-8"))
        assert raw == expected_nb
        for cell in raw["cells"]:
            if cell["cell_type"] == "code":
                assert cell["outputs"] == []
                ast.parse("".join(cell["source"]))
