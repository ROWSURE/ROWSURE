"""Loopback development API. Decisions come only from exact fixture/task matches."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import base64
import hashlib
import sqlite3
import time
import json
from typing import Literal
from fastapi import FastAPI, File, Form, Header, HTTPException, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from rowsure.contracts import Fault, Page, Read, Request, Strict, Decision, Resolution, Witness
from rowsure.ingest import render, MAX_BYTES
from rowsure.fakes import load_case, load_request_page
from rowsure.pipeline import fake_pipeline
from rowsure.policy import decide
from rowsure.reconcile import build as reconcile_build
from rowsure.review_page import render_decision, render_study_screen

DDL = """
CREATE TABLE IF NOT EXISTS session(id TEXT PRIMARY KEY,secret TEXT,expires INTEGER);
CREATE TABLE IF NOT EXISTS page(id TEXT PRIMARY KEY,session TEXT REFERENCES session ON DELETE CASCADE,
  metadata TEXT,preview BLOB);
CREATE TABLE IF NOT EXISTS request(id TEXT PRIMARY KEY,page_id TEXT REFERENCES page ON DELETE CASCADE,
  key TEXT,task TEXT,session TEXT REFERENCES session ON DELETE CASCADE,UNIQUE(session,key));
CREATE TABLE IF NOT EXISTS decision(id TEXT PRIMARY KEY,request_id TEXT REFERENCES request ON DELETE CASCADE,
  arm TEXT,record TEXT,UNIQUE(request_id,arm));
CREATE TABLE IF NOT EXISTS read(id TEXT PRIMARY KEY,request_id TEXT REFERENCES request ON DELETE CASCADE,record TEXT);
CREATE TABLE IF NOT EXISTS slot(id TEXT PRIMARY KEY,request_id TEXT REFERENCES request ON DELETE CASCADE,record TEXT);
CREATE TABLE IF NOT EXISTS resolution(id TEXT PRIMARY KEY,decision_id TEXT REFERENCES decision ON DELETE CASCADE,
  previous_version INTEGER,record TEXT,created INTEGER,UNIQUE(decision_id,previous_version));
CREATE TABLE IF NOT EXISTS study_event(id TEXT PRIMARY KEY,session TEXT REFERENCES session ON DELETE CASCADE,
  request_id TEXT REFERENCES request ON DELETE CASCADE,screen TEXT,elapsed_ms INTEGER,clicks INTEGER,
  answer TEXT,created INTEGER);
CREATE TRIGGER IF NOT EXISTS immutable BEFORE UPDATE ON decision BEGIN SELECT RAISE(ABORT,'immutable'); END;
"""


class Task(Strict):
    page_id: str
    adapter: Literal["campus_fee", "generic_lookup"]
    mode: Literal["specific", "common", "row", "question"]
    programme: str | None = None
    row: str | None = None
    column: str | None = None
    table_title: str | None = None
    basis: str | None = None
    currency: str | None = None
    question: str | None = None
    is_table_crop: bool = False


class Edit(Strict):
    action: Literal["manual", "unresolved"]
    expected_version: int
    value: str | None


class StudyEvent(Strict):
    request_id: str
    screen: Literal["page_only", "rowsure"]
    elapsed_ms: int
    clicks: int
    answer: str | None = None


class JobImport(Strict):
    read: Read | None = None
    witness: Witness | None = None


def uid():
    return uuid4().hex


def secret(token):
    return hashlib.sha256(token.encode()).hexdigest()


def fixture_result(q, page):
    for name in (
        "common",
        "specific",
        "absent",
        "fault",
        "need_column",
        "row",
        "question",
        "nit_b5",
    ):
        req, original = load_request_page(name)
        if page["source_sha256"] != original.source_sha256:
            continue
        fields = set(Task.model_fields) - {"page_id"}
        if req.model_dump(include=fields) != q.model_dump(include=fields):
            continue
        d = fake_pipeline(name).run(req, original, req.arm)
        return d.model_copy(
            update=dict(request_id=q.request_id, run_id=q.run_id, page_hash=q.page_hash)
        ), load_case(name)
    return Decision(
        request_id=q.request_id,
        page_hash=q.page_hash,
        arm=q.arm,
        run_id=q.run_id,
        status="REVIEW",
        value=None,
        reasons=["NO_FIXTURE"],
    ), None


def create_app(database="private/api.sqlite", ttl=1800, purge_on_startup=False):
    app = FastAPI(title="RowSure • local fixture replay")
    path = Path(database)
    path.parent.mkdir(exist_ok=True, parents=True)

    @contextmanager
    def transaction():
        db = sqlite3.connect(path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            with db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM session WHERE expires<=?", (int(time.time()),))
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    with sqlite3.connect(path) as db:
        db.executescript(DDL)
    db.close()
    if purge_on_startup:
        with transaction() as db:
            db.execute("DELETE FROM session")
    with transaction():
        pass

    def auth(db, token):
        s = db.execute(
            "SELECT id FROM session WHERE secret=? AND expires>?", (secret(token), int(time.time()))
        ).fetchone()
        if not s:
            raise HTTPException(404)
        return s[0]

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid request"}, status_code=422)

    @app.post("/v1/pages", status_code=201)
    def upload(
        file: UploadFile = File(...),
        approved: bool = Form(False),
        page_index: int = Form(0),
        source: Literal["fictional", "public"] = Form(...),
    ):
        if not approved:
            raise HTTPException(422)
        data = file.file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413)
        with TemporaryDirectory() as folder:
            page = render(data, page_index, output_dir=folder)
            if isinstance(page, Fault):
                raise HTTPException(415 if page.code == "WRONG_TYPE" else 422)
            preview = Path(page.image_path).read_bytes()
        pid, sid, token = uid(), uid(), uid() + uid()
        with transaction() as db:
            db.execute(
                "INSERT INTO session VALUES(?,?,?)", (sid, secret(token), int(time.time() + ttl))
            )
            db.execute(
                "INSERT INTO page VALUES(?,?,?,?)",
                (pid, sid, page.model_dump_json(exclude={"image_path"}), preview),
            )
        return dict(
            page_id=pid, session_id=sid, session_token=token, width=page.width, height=page.height
        )

    @app.get("/v1/pages/{pid}/preview")
    def preview(pid: str, x_session_token: str = Header()):
        with transaction() as db:
            sid = auth(db, x_session_token)
            row = db.execute(
                "SELECT preview FROM page WHERE id=? AND session=?", (pid, sid)
            ).fetchone()
            if not row:
                raise HTTPException(404)
            return Response(row[0], media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.post("/v1/requests", status_code=202)
    def submit(
        task: Task,
        x_session_token: str = Header(),
        idempotency_key: str = Header(min_length=1, max_length=128),
    ):
        with transaction() as db:
            sid = auth(db, x_session_token)
            previous = db.execute(
                "SELECT id,task FROM request WHERE session=? AND key=?", (sid, idempotency_key)
            ).fetchone()
            body = task.model_dump_json()
            if previous:
                if previous["task"] != body:
                    raise HTTPException(409)
                return {"request_id": previous["id"]}
            row = db.execute(
                "SELECT metadata FROM page WHERE id=? AND session=?", (task.page_id, sid)
            ).fetchone()
            if not row:
                raise HTTPException(404)
            page = json.loads(row[0])
            rid = uid()
            try:
                q = Request(
                    **task.model_dump(),
                    run_id=sid,
                    request_id=rid,
                    arm="F",
                    page_hash=page["page_hash"],
                )
            except ValueError:
                raise HTTPException(422)
            d, case = fixture_result(q, page)
            db.execute(
                "INSERT INTO request VALUES(?,?,?,?,?)",
                (rid, task.page_id, idempotency_key, body, sid),
            )
            db.execute(
                "INSERT INTO decision VALUES(?,?,?,?)", (uid(), rid, d.arm, d.model_dump_json())
            )
            if case:
                db.execute("INSERT INTO read VALUES(?,?,?)", (uid(), rid, json.dumps(case["read"])))
                for s in case["evidence"]["slots"]:
                    db.execute("INSERT INTO slot VALUES(?,?,?)", (uid(), rid, json.dumps(s)))
        return {"request_id": rid}

    def decision(db, sid, rid=None, did=None):
        d = db.execute(
            """SELECT d.*, (SELECT count(*) FROM resolution WHERE decision_id=d.id) AS version
          FROM decision d JOIN request r ON r.id=d.request_id WHERE r.session=? AND (r.id=? OR d.id=?)""",
            (sid, rid, did),
        ).fetchone()
        if not d:
            raise HTTPException(404)
        return d, Decision.model_validate_json(d["record"])

    @app.get("/v1/requests/{rid}")
    def get(rid: str, x_session_token: str = Header()):
        with transaction() as db:
            rec, d = decision(db, auth(db, x_session_token), rid=rid)
            return dict(
                decision_id=rec["id"],
                version=rec["version"],
                mode="fixture",
                decision=d.model_dump(),
            )

    @app.get("/v1/requests/{rid}/view", response_class=HTMLResponse)
    def view(rid: str, study: str | None = None, x_session_token: str = Header()):
        with transaction() as db:
            sid = auth(db, x_session_token)
            rec, d = decision(db, sid, rid=rid)
            req_row = db.execute(
                "SELECT task, page_id FROM request WHERE id=? AND session=?", (rid, sid)
            ).fetchone()
            page_row = db.execute(
                "SELECT metadata FROM page WHERE id=? AND session=?", (req_row["page_id"], sid)
            ).fetchone()
            meta = json.loads(page_row["metadata"])
            page_obj = Page(**meta, image_path=f"/v1/pages/{req_row['page_id']}/preview")
            task = Task.model_validate_json(req_row["task"])
            req_obj = Request(
                **task.model_dump(),
                run_id=d.run_id,
                request_id=rid,
                arm=d.arm,
                page_hash=d.page_hash,
            )
            slot_rows = db.execute("SELECT record FROM slot WHERE request_id=?", (rid,)).fetchall()
            slots = [json.loads(r["record"]) for r in slot_rows]
            boxes = {"tables": [], "cells": [{"col": s.get("column"), "bbox": s["bbox"]} for s in slots]}
            res_rows = db.execute(
                "SELECT record FROM resolution WHERE decision_id=? ORDER BY previous_version",
                (rec["id"],),
            ).fetchall()
            resolutions = [json.loads(r["record"]) for r in res_rows]
            if study in ("page_only", "rowsure"):
                return render_study_screen(
                    req_obj,
                    page_obj,
                    d,
                    screen=study,
                    boxes=boxes,
                    preview_url=f"/v1/pages/{req_row['page_id']}/preview",
                )
            return render_decision(
                req_obj,
                page_obj,
                d,
                boxes=boxes,
                mode="REPLAY",
                resolutions=resolutions,
                preview_url=f"/v1/pages/{req_row['page_id']}/preview",
            )

    @app.post("/v1/study/events", status_code=201)
    def study_event(event: StudyEvent, x_session_token: str = Header()):
        if event.elapsed_ms < 0 or event.clicks < 0:
            raise HTTPException(422)
        with transaction() as db:
            sid = auth(db, x_session_token)
            req = db.execute(
                "SELECT id FROM request WHERE id=? AND session=?", (event.request_id, sid)
            ).fetchone()
            if not req:
                raise HTTPException(404)
            eid = uid()
            db.execute(
                "INSERT INTO study_event VALUES(?,?,?,?,?,?,?,?)",
                (
                    eid,
                    sid,
                    event.request_id,
                    event.screen,
                    event.elapsed_ms,
                    event.clicks,
                    event.answer,
                    int(time.time()),
                ),
            )
            return dict(event_id=eid)

    @app.post("/v1/requests/{rid}/export")
    def export_job(rid: str, x_session_token: str = Header()):
        with transaction() as db:
            sid = auth(db, x_session_token)
            _, d = decision(db, sid, rid=rid)
            req_row = db.execute(
                "SELECT task, page_id FROM request WHERE id=? AND session=?", (rid, sid)
            ).fetchone()
            page_row = db.execute(
                "SELECT metadata, preview FROM page WHERE id=? AND session=?",
                (req_row["page_id"], sid),
            ).fetchone()
            return dict(
                request_id=rid,
                page_hash=d.page_hash,
                task=json.loads(req_row["task"]),
                image_b64=base64.b64encode(page_row["preview"]).decode("ascii"),
            )

    @app.post("/v1/requests/{rid}/import")
    def import_job(rid: str, payload: JobImport, x_session_token: str = Header()):
        with transaction() as db:
            sid = auth(db, x_session_token)
            _, d = decision(db, sid, rid=rid)
            if payload.read is None:
                return dict(status="unavailable", decision=d.model_dump())
            r = payload.read
            if r.request_id != rid or r.page_hash != d.page_hash:
                raise HTTPException(409)
            req_row = db.execute(
                "SELECT task, page_id FROM request WHERE id=? AND session=?", (rid, sid)
            ).fetchone()
            page_row = db.execute(
                "SELECT metadata FROM page WHERE id=? AND session=?", (req_row["page_id"], sid)
            ).fetchone()
            meta = json.loads(page_row["metadata"])
            page_obj = Page(
                **(meta | {"run_id": d.run_id, "arm": d.arm, "page_id": req_row["page_id"]}),
                image_path=f"private/api/{req_row['page_id']}.png",
            )
            task = Task.model_validate_json(req_row["task"])
            req_obj = Request(
                **task.model_dump(),
                run_id=d.run_id,
                request_id=rid,
                arm=d.arm,
                page_hash=d.page_hash,
            )
            if payload.witness is None:
                return dict(status="unavailable", decision=d.model_dump())
            w = payload.witness
            if w.page_hash != d.page_hash or w.run_id != d.run_id:
                raise HTTPException(409)
            evidence = reconcile_build(req_obj, page_obj, [r], w, req_obj.adapter)
            live_decision = decide(evidence, {"allow_common": True})
            return dict(status="LIVE", decision=live_decision.model_dump())

    @app.post("/v1/decisions/{did}/resolutions", status_code=201)
    def resolve(did: str, edit: Edit, x_session_token: str = Header()):
        with transaction() as db:
            rec, d = decision(db, auth(db, x_session_token), did=did)
            if d.status != "REVIEW" or edit.expected_version != rec["version"]:
                raise HTTPException(409)
            if edit.value is not None and (not edit.value.strip() or len(edit.value) > 80):
                raise HTTPException(422)
            try:
                res = Resolution(
                    **d.model_dump(include={"run_id", "arm", "request_id", "page_hash"}),
                    decision_id=did,
                    **edit.model_dump(),
                )
            except ValueError:
                raise HTTPException(422)
            ident = uid()
            db.execute(
                "INSERT INTO resolution VALUES(?,?,?,?,?)",
                (ident, did, rec["version"], res.model_dump_json(), int(time.time())),
            )
            return dict(resolution_id=ident, decision_id=did, version=rec["version"] + 1)

    @app.delete("/v1/sessions/{sid}", status_code=204)
    def delete(sid: str, x_session_token: str = Header()):
        with transaction() as db:
            if sid != auth(db, x_session_token):
                raise HTTPException(404)
            db.execute("DELETE FROM session WHERE id=?", (sid,))
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise HTTPException(500)
        return Response(status_code=204)

    return app


def run_local_server(database="private/api.sqlite", port=8000):
    """Run the loopback-only review server with startup session purge."""
    import uvicorn

    app = create_app(database=database, ttl=1800, purge_on_startup=True)
    uvicorn.run(app, host="127.0.0.1", port=port)
