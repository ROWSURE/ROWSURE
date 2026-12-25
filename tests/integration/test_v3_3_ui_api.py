"""Integration tests for v3.3: two-panel UI, study mode, privacy, and job export/import."""
from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient

from rowsure.api import Task, create_app
from rowsure.fakes import load_request_page
from rowsure.pipeline import fake_pipeline
from rowsure.review_page import render_decision, render_study_screen


def test_v3_3_two_panel_html_and_xss_escaping():
    q, page = load_request_page("need_column")
    decision = fake_pipeline("need_column").run(q, page, q.arm)
    bad_decision = decision.model_copy(update={"reasons": ["<script>alert(1)</script>"]})
    boxes = {
        "tables": [{"table_id": "t1", "bbox": {"x0": 10, "y0": 20, "x1": 200, "y1": 100}}],
        "cells": [{"col": "Plan A", "bbox": {"x0": 50, "y0": 40, "x1": 120, "y1": 80}}],
    }

    html = render_decision(q, page, bad_decision, boxes=boxes, mode="LIVE")
    assert "LIVE" in html
    assert "#1 t1" in html
    assert "#2 Plan A" in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html

    study_html = render_study_screen(q, page, bad_decision, screen="page_only")
    assert 'data-study-screen="page_only"' in study_html
    assert "LIVE" not in study_html


def test_v3_3_api_view_study_events_and_startup_purge(tmp_path):
    db = tmp_path / "v33.sqlite"
    client = TestClient(create_app(db))
    data = Path("fixtures/common.png").read_bytes()
    session = client.post(
        "/v1/pages",
        files={"file": ("common.png", data)},
        data={"approved": "true", "source": "fictional"},
    ).json()
    headers = {"X-Session-Token": session["session_token"], "Idempotency-Key": "v33"}
    q, _ = load_request_page("common")
    task = q.model_dump(include=set(Task.model_fields)) | {"page_id": session["page_id"]}
    rid = client.post("/v1/requests", headers=headers, json=task).json()["request_id"]

    view = client.get(f"/v1/requests/{rid}/view", headers=headers)
    assert view.status_code == 200
    assert "REPLAY" in view.text

    study_view = client.get(f"/v1/requests/{rid}/view?study=page_only", headers=headers)
    assert study_view.status_code == 200
    assert 'data-study-screen="page_only"' in study_view.text

    ev = client.post(
        "/v1/study/events",
        headers={"X-Session-Token": session["session_token"]},
        json={"request_id": rid, "screen": "page_only", "elapsed_ms": 1200, "clicks": 3, "answer": "12000"},
    )
    assert ev.status_code == 201

    # Restart with purge_on_startup=True wipes all session/study data
    client_restarted = TestClient(create_app(db, purge_on_startup=True))
    assert client_restarted.get(f"/v1/requests/{rid}/view", headers=headers).status_code == 404
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM study_event").fetchone()[0] == 0


def test_v3_3_job_export_and_import_strict_matching(tmp_path):
    from io import BytesIO
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (800, 600), "white").save(buf, format="PNG")
    db = tmp_path / "job.sqlite"
    client = TestClient(create_app(db))
    session = client.post(
        "/v1/pages",
        files={"file": ("clean.png", buf.getvalue())},
        data={"approved": "true", "source": "fictional"},
    ).json()
    headers = {"X-Session-Token": session["session_token"], "Idempotency-Key": "job1"}
    from rowsure.fault_inject import make_clean_case

    q_clean, _, r_clean, w_clean, base_val, _, _ = make_clean_case(0, mode="common")
    task = q_clean.model_dump(include=set(Task.model_fields)) | {"page_id": session["page_id"]}
    rid = client.post("/v1/requests", headers=headers, json=task).json()["request_id"]

    exported = client.post(f"/v1/requests/{rid}/export", headers={"X-Session-Token": session["session_token"]})
    assert exported.status_code == 200
    job = exported.json()
    assert job["request_id"] == rid
    assert job["image_b64"]

    # Missing GPU read -> unavailable
    unavail = client.post(
        f"/v1/requests/{rid}/import",
        headers={"X-Session-Token": session["session_token"]},
        json={"read": None, "witness": None},
    )
    assert unavail.status_code == 200
    assert unavail.json()["status"] == "unavailable"

    # Mismatched page_hash -> 409 (never falls back to cached answer)
    bad_read = r_clean.model_copy(update={"request_id": rid, "page_hash": "0" * 64})
    mismatch = client.post(
        f"/v1/requests/{rid}/import",
        headers={"X-Session-Token": session["session_token"]},
        json={"read": bad_read.model_dump(), "witness": None},
    )
    assert mismatch.status_code == 409

    # Valid matching Read + Witness -> LIVE decision
    good_read = r_clean.model_copy(
        update={
            "request_id": rid,
            "run_id": session["session_id"],
            "page_hash": job["page_hash"],
            "arm": "F",
        }
    )
    good_witness = w_clean.model_copy(
        update={
            "run_id": session["session_id"],
            "page_hash": job["page_hash"],
            "arm": "F",
        }
    )
    live = client.post(
        f"/v1/requests/{rid}/import",
        headers={"X-Session-Token": session["session_token"]},
        json={"read": good_read.model_dump(), "witness": good_witness.model_dump()},
    )
    assert live.status_code == 200
    assert live.json()["status"] == "LIVE"
    assert live.json()["decision"]["status"] == "ACCEPT"
    assert live.json()["decision"]["value"] == base_val
