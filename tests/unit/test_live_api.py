"""Mocked unit tests for live_api (0 live BharatGen API calls)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from live_api.app import MAX_UPLOAD_BYTES, create_app
from rowsure.contracts import Witness

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PNG = ROOT / "release/replay/phase4/pages/eval-1-1-clean.png"
BLIND_INPUT = ROOT / "release/replay/phase4/blind-replay-input.json"


def _saved_witness() -> Witness:
    items = json.loads(BLIND_INPUT.read_text(encoding="utf-8"))
    item = next(x for x in items if x["request"]["page_id"] == "eval-1-1-clean")
    return Witness.model_validate(item["witness"]).model_copy(
        update={"run_id": "live-api", "arm": "S"}
    )

MOCK_READ_JSON = json.dumps(
    {
        "status": "ok",
        "title": "Evaluation fee table",
        "row": "Residence charge",
        "column": "Plan C",
        "basis": "semester",
        "currency": "INR",
        "cells": [{"column": "Plan C", "raw": "57,916", "note": None}],
        "primary": "57,916",
    }
)


def _client(tmp_path: Path, max_calls: int = 200) -> TestClient:
    app = create_app(
        state_path=tmp_path / "state.json",
        max_judge_calls=max_calls,
        tessdata_dir="/usr/share/tesseract/tessdata",
    )
    return TestClient(app)


def test_health_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVE_API_ENABLED", "true")
    monkeypatch.delenv("BHARATGEN_API_KEY", raising=False)
    client = _client(tmp_path, max_calls=50)
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["enabled"] is True
    assert data["configured"] is False
    assert data["max_calls"] == 50
    assert data["remaining_calls"] == 50


def test_verify_hinglish_and_dedup_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("BHARATGEN_API_KEY", "test-secret-not-real")
    monkeypatch.setenv("LIVE_API_ENABLED", "true")
    client = _client(tmp_path, max_calls=10)
    img_bytes = SAMPLE_PNG.read_bytes()

    with (
        patch("live_api.app._call_bharatgen") as mock_call,
        patch("live_api.app.RealWitness.extract", return_value=_saved_witness()),
    ):
        mock_call.return_value = (MOCK_READ_JSON, {"prompt_tokens": 1200, "completion_tokens": 60})
        resp1 = client.post(
            "/verify",
            files={"file": ("eval-1-1-clean.png", img_bytes, "image/png")},
            data={
                "question": "Plan C mein UG ka residence charge har semester kitna hai?",
                "table_title": "Evaluation fee table",
            },
        )
        assert resp1.status_code == 200, resp1.text
        d1 = resp1.json()
        assert d1["post_freeze"] is True
        assert d1["label"] == "Live Patram 1.5 API (post-freeze)"
        assert d1["cached"] is False
        assert d1["decision"]["status"] == "ACCEPT"
        assert d1["decision"]["value"] == "57,916"
        assert d1["rowsure_n"]["status"] == "ACCEPT"
        assert d1["remaining_calls"] == 9
        assert isinstance(d1["pixel_boxes"], list) and len(d1["pixel_boxes"]) >= 1
        assert "data:image" not in resp1.text

        # Second identical call hits dedup cache: 0 extra upstream calls, same remaining_calls.
        resp2 = client.post(
            "/verify",
            files={"file": ("eval-1-1-clean.png", img_bytes, "image/png")},
            data={
                "question": "Plan C mein UG ka residence charge har semester kitna hai?",
                "table_title": "Evaluation fee table",
            },
        )
        assert resp2.status_code == 200
        d2 = resp2.json()
        assert d2["cached"] is True
        assert d2["decision"]["value"] == "57,916"
        assert mock_call.call_count == 1
        assert client.get("/health").json()["remaining_calls"] == 9


def test_spend_cap_and_kill_switch_return_503(tmp_path, monkeypatch):
    monkeypatch.setenv("BHARATGEN_API_KEY", "test-secret-not-real")
    monkeypatch.setenv("LIVE_API_ENABLED", "true")
    client = _client(tmp_path, max_calls=1)
    img_bytes = SAMPLE_PNG.read_bytes()

    with (
        patch("live_api.app._call_bharatgen") as mock_call,
        patch("live_api.app.RealWitness.extract", return_value=_saved_witness()),
    ):
        mock_call.return_value = (MOCK_READ_JSON, {"prompt_tokens": 100, "completion_tokens": 20})
        first = client.post(
            "/verify",
            files={"file": ("page.png", img_bytes, "image/png")},
            data={
                "programme": "UG",
                "row": "Residence charge",
                "column": "Plan C",
                "basis": "semester",
                "currency": "INR",
                "table_title": "Evaluation fee table",
            },
        )
        assert first.status_code == 200

        # Different column bypasses cache and hits MAX_JUDGE_CALLS=1 cap.
        second = client.post(
            "/verify",
            files={"file": ("page.png", img_bytes, "image/png")},
            data={
                "programme": "UG",
                "row": "Residence charge",
                "column": "Plan B",
                "basis": "semester",
                "currency": "INR",
                "table_title": "Evaluation fee table",
            },
        )
        assert second.status_code == 503
        assert "kaggle/judge_demo.ipynb" in second.json()["fallback_notebook"]

    monkeypatch.setenv("LIVE_API_ENABLED", "false")
    disabled = client.post(
        "/verify",
        files={"file": ("page.png", img_bytes, "image/png")},
        data={"programme": "UG", "row": "Residence charge", "basis": "semester", "currency": "INR"},
    )
    assert disabled.status_code == 503


def test_invalid_and_oversized_uploads_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("BHARATGEN_API_KEY", "test-secret-not-real")
    client = _client(tmp_path)

    bad_type = client.post(
        "/verify",
        files={"file": ("bad.txt", b"not an image", "text/plain")},
        data={"programme": "UG", "row": "Residence charge", "basis": "semester", "currency": "INR"},
    )
    assert bad_type.status_code == 400

    too_big = client.post(
        "/verify",
        files={"file": ("huge.png", b"\x89PNG\r\n\x1a\n" + b"0" * MAX_UPLOAD_BYTES, "image/png")},
        data={"programme": "UG", "row": "Residence charge", "basis": "semester", "currency": "INR"},
    )
    assert too_big.status_code == 413


def test_rate_limit_and_cors(tmp_path, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    client = _client(tmp_path)

    cors_ok = client.options(
        "/verify",
        headers={"Origin": "https://rowsure.github.io", "Access-Control-Request-Method": "POST"},
    )
    assert cors_ok.headers.get("access-control-allow-origin") == "https://rowsure.github.io"

    cors_bad = client.options(
        "/verify",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert cors_bad.headers.get("access-control-allow-origin") is None

    for _ in range(2):
        client.post(
            "/verify",
            files={"file": ("bad.txt", b"x", "text/plain")},
            data={"programme": "UG", "row": "R", "basis": "semester", "currency": "INR"},
        )
    limited = client.post(
        "/verify",
        files={"file": ("bad.txt", b"x", "text/plain")},
        data={"programme": "UG", "row": "R", "basis": "semester", "currency": "INR"},
    )
    assert limited.status_code == 429
