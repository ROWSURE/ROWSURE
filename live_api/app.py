"""Tiny Render Free live proxy for RowSure using BharatGen Patram 1.5 + frozen S."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, File, Form, HTTPException, Request as FastAPIRequest, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from post_freeze.multilingual.question_parser import parse as parse_question  # noqa: E402
from post_freeze.notice_check import notice_check  # noqa: E402
from rowsure.arms import run as run_verifier  # noqa: E402
from rowsure.contracts import Fault, Page, Read, Request, Witness  # noqa: E402
from rowsure.locate import RealWitness  # noqa: E402
from rowsure.reader import parse_structured, recover_primary  # noqa: E402
from rowsure.reconcile import select as select_cells  # noqa: E402

BHARATGEN_CHAT_URL = "https://api-fnvaqy8u.bharatgen.com/v1/chat/completions"
MODEL_NAME = "patram1.5-7B"
KAGGLE_FALLBACK_URL = "https://github.com/ROWSURE/ROWSURE/blob/main/kaggle/judge_demo.ipynb"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 12_000_000
DEFAULT_CORS = ["https://rowsure.github.io"]


def _env_bool(name: str, default: bool = True) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_tessdata() -> str:
    candidates = [
        os.environ.get("TESSDATA_PREFIX", ""),
        str(ROOT / "private" / "tessdata"),
        "/usr/share/tesseract/tessdata",
        "/usr/share/tesseract-ocr/5/tessdata",
        "/usr/share/tesseract-ocr/4.00/tessdata",
    ]
    for candidate in candidates:
        if candidate and (Path(candidate) / "eng.traineddata").is_file():
            return candidate
    return str(ROOT / "private" / "tessdata")


class SpendStore:
    """Thread-safe persistent spend counter and deduplication cache."""

    def __init__(self, state_path: Path, max_calls: int) -> None:
        self.state_path = state_path
        self.max_calls = max_calls
        self._lock = threading.Lock()
        self._used_calls = 0
        self._cache: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if self.state_path.is_file():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                self._used_calls = int(data.get("used_calls", 0))
            except Exception:
                self._used_calls = 0

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"used_calls": self._used_calls}), encoding="utf-8")
        tmp.replace(self.state_path)

    def remaining(self) -> int:
        with self._lock:
            return max(0, self.max_calls - self._used_calls)

    def used(self) -> int:
        with self._lock:
            return self._used_calls

    def get_cached(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            cached = self._cache.get(key)
            return dict(cached) if cached is not None else None

    def set_cached(self, key: str, value: dict[str, Any]) -> None:
        with self._lock:
            if len(self._cache) >= 256:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = dict(value)

    def reserve_call(self) -> bool:
        with self._lock:
            if self._used_calls >= self.max_calls:
                return False
            self._used_calls += 1
            self._save()
            return True


class RateLimiter:
    """Simple sliding-window rate limiter per client IP/session."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True


def _load_policy() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "configs" / "policy.yaml").read_text(encoding="utf-8"))


def _load_prompt_template() -> str:
    return (ROOT / "prompts" / "block_json.txt").read_text(encoding="utf-8")


def _extract_pixel_boxes(q: Request, witness: Witness) -> list[dict[str, Any]]:
    """Return bounding boxes for matched table cells using existing RowSure layout."""
    if witness.status != "read":
        return []
    try:
        table, entries = select_cells(q, witness, q.row, q.table_title, column=q.column)
    except Exception:
        return []
    boxes: list[dict[str, Any]] = []
    if getattr(table, "bbox", None) is not None:
        boxes.append({"role": "table", **table.bbox.model_dump()})
    for _, cell in entries:
        boxes.append(
            {
                "role": "cell",
                "row": cell.row,
                "col": cell.col,
                "raw": cell.raw,
                **cell.bbox.model_dump(),
            }
        )
    return boxes


def _validate_image(data: bytes) -> tuple[int, int, str]:
    if not data:
        raise HTTPException(status_code=400, detail="Empty file upload.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds 5 MB limit.")
    is_png = data.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpg = data.startswith(b"\xff\xd8\xff")
    if not (is_png or is_jpg):
        raise HTTPException(status_code=400, detail="Only PNG or JPG images are supported.")
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as img:
            width, height = img.size
            if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
                raise HTTPException(status_code=400, detail="Invalid or oversized image dimensions.")
            img.verify()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image file: {type(exc).__name__}") from exc
    return width, height, ("image/png" if is_png else "image/jpeg")


def _call_bharatgen(
    image_bytes: bytes,
    mime_type: str,
    prompt_text: str,
    api_key: str,
    upstream_url: str,
    timeout: float = 45.0,
) -> tuple[str, dict[str, Any]]:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                    {"type": "text", "text": prompt_text},
                ],
            }
        ],
        "temperature": 0.0,
        "max_tokens": 512,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(upstream_url, json=payload, headers=headers)
        resp.raise_for_status()
        body = resp.json()
    choices = body.get("choices") or []
    if not choices:
        raise ValueError("Empty choices from upstream model.")
    raw_text = choices[0]["message"]["content"]
    usage = body.get("usage") or {}
    return raw_text, usage


def create_app(
    *,
    state_path: str | Path | None = None,
    max_judge_calls: int | None = None,
    upstream_url: str | None = None,
    tessdata_dir: str | None = None,
) -> FastAPI:
    app = FastAPI(title="RowSure Live Proxy", version="2.0")

    cors_raw = os.environ.get("CORS_ORIGINS", "")
    origins = [o.strip() for o in cors_raw.split(",") if o.strip()] if cors_raw else DEFAULT_CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    resolved_state = Path(
        state_path or os.environ.get("LIVE_API_STATE_PATH", "/tmp/rowsure_live_api_state.json")
    )
    resolved_max = (
        max_judge_calls
        if max_judge_calls is not None
        else int(os.environ.get("MAX_JUDGE_CALLS", "200"))
    )
    resolved_upstream = upstream_url or os.environ.get("BHARATGEN_API_URL", BHARATGEN_CHAT_URL)
    resolved_tessdata = tessdata_dir or _resolve_tessdata()

    spend = SpendStore(resolved_state, resolved_max)
    limiter = RateLimiter(
        max_requests=int(os.environ.get("RATE_LIMIT_REQUESTS", "20")),
        window_seconds=int(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", "60")),
    )
    policy = _load_policy()
    prompt_template = _load_prompt_template()

    app.state.spend = spend
    app.state.limiter = limiter

    def _service_unavailable(reason: str) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "error": "live_api_unavailable",
                "detail": reason,
                "fallback_notebook": KAGGLE_FALLBACK_URL,
                "message": (
                    f"{reason} You can run full open-weight verification in the Kaggle notebook."
                ),
            },
        )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "enabled": _env_bool("LIVE_API_ENABLED", True),
            "configured": bool(os.environ.get("BHARATGEN_API_KEY", "").strip()),
            "model": MODEL_NAME,
            "remaining_calls": spend.remaining(),
            "used_calls": spend.used(),
            "max_calls": spend.max_calls,
        }

    @app.post("/verify")
    async def verify_page(
        request: FastAPIRequest,
        file: UploadFile = File(...),
        question: str | None = Form(default=None),
        programme: str | None = Form(default=None),
        row: str | None = Form(default=None),
        column: str | None = Form(default=None),
        basis: str | None = Form(default=None),
        currency: str | None = Form(default=None),
        table_title: str | None = Form(default=None),
        year: str | None = Form(default=None),
        adapter: str = Form(default="campus_fee"),
        mode: str = Form(default="specific"),
    ) -> JSONResponse:
        if not _env_bool("LIVE_API_ENABLED", True):
            return _service_unavailable("Live API is temporarily disabled.")

        client_ip = request.client.host if request.client else "unknown"
        session_id = request.headers.get("x-session-id", "")
        if not limiter.allow(f"{client_ip}:{session_id}"):
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait a minute.")

        raw_bytes = await file.read()
        width, height, mime_type = _validate_image(raw_bytes)
        page_hash = hashlib.sha256(raw_bytes).hexdigest()

        parsed_info: dict[str, Any] | None = None
        if question and question.strip():
            parsed_info = parse_question(question.strip(), currency=currency or "INR")
            pf = parsed_info["fields"]
            programme = programme or pf.get("programme")
            row = row or pf.get("fee_row")
            column = column or pf.get("column")
            basis = basis or pf.get("period")
            currency = currency or pf.get("currency")
            year = year or pf.get("year")
            if parsed_info["clarification_needed"] and not all(
                (programme, row, basis, currency)
            ):
                raise HTTPException(
                    status_code=422,
                    detail={
                        "clarification_needed": True,
                        "issues": parsed_info["issues"],
                        "fields": pf,
                    },
                )

        if adapter not in ("campus_fee", "generic_lookup"):
            raise HTTPException(status_code=400, detail="Invalid adapter.")
        if mode not in ("specific", "common", "row", "question"):
            raise HTTPException(status_code=400, detail="Invalid mode.")
        if adapter == "campus_fee" and not all((programme, row, basis, currency)):
            raise HTTPException(
                status_code=422,
                detail="Campus fee lookup requires programme, row, basis, and currency.",
            )

        canonical = {
            "adapter": adapter,
            "mode": mode,
            "programme": programme,
            "row": row,
            "column": column,
            "basis": basis,
            "currency": currency,
            "table_title": table_title or (f"{programme} {year}".strip() if year else None),
            "year": year,
        }
        cache_key = hashlib.sha256(
            f"{page_hash}:{json.dumps(canonical, sort_keys=True)}".encode("utf-8")
        ).hexdigest()

        cached = spend.get_cached(cache_key)
        if cached is not None:
            cached["cached"] = True
            return JSONResponse(status_code=200, content=cached)

        api_key = os.environ.get("BHARATGEN_API_KEY", "").strip()
        if not api_key:
            return _service_unavailable("Live API credential is not configured.")
        if not spend.reserve_call():
            return _service_unavailable("Live judge call budget has been reached.")

        started = time.perf_counter()
        with TemporaryDirectory() as tmpdir:
            ext = ".png" if mime_type == "image/png" else ".jpg"
            img_path = Path(tmpdir) / f"page{ext}"
            img_path.write_bytes(raw_bytes)

            page = Page(
                run_id="live-api",
                page_hash=page_hash,
                arm="S",
                page_id=page_hash[:16],
                source_sha256=page_hash,
                page_index=0,
                image_path=str(img_path),
                width=width,
                height=height,
                dpi=200,
                transform=[1.0, 0.0, 0.0, 1.0, 0.0, 0.0],
            )
            req = Request(
                run_id="live-api",
                page_hash=page_hash,
                arm="S",
                request_id=cache_key[:16],
                page_id=page.page_id,
                adapter=adapter,
                mode=mode,
                programme=programme,
                row=row,
                column=column,
                basis=basis,
                currency=currency,
                question=question.strip() if question else None,
                table_title=canonical["table_title"],
                is_table_crop=False,
            )
            witness = RealWitness(tessdata=resolved_tessdata).extract(page)

        task_payload = req.model_dump(
            include={"mode", "table_title", "programme", "row", "column", "basis", "currency", "question"}
        )
        prompt = prompt_template.replace("{task_json}", json.dumps(task_payload, ensure_ascii=False))

        try:
            raw_text, usage = _call_bharatgen(
                raw_bytes, mime_type, prompt, api_key, resolved_upstream
            )
        except Exception as exc:
            return _service_unavailable(f"Upstream inference failed ({type(exc).__name__}).")

        elapsed_s = time.perf_counter() - started
        meta = dict(
            run_id="live-api",
            page_hash=page_hash,
            arm="B1",
            request_id=req.request_id,
            origin="model",
            prompt_id="block_json",
            elapsed_seconds=elapsed_s,
            n_in_tokens=usage.get("prompt_tokens"),
            n_out_tokens=usage.get("completion_tokens"),
        )
        try:
            parsed_read, fenced = parse_structured(raw_text)
            read = Read(
                **meta,
                **parsed_read,
                fence_stripped=fenced,
                native_abstain=parsed_read["status"] == "absent",
            )
            read = recover_primary(req, read)
        except Exception as exc:
            read = Read(
                **meta,
                status="fault",
                fault=Fault(code="PARSE_FAULT", detail=str(exc)[:200]),
            )

        decision_s = run_verifier(req, page, {"B1": read}, witness, "S", policy)
        decision_n = notice_check(decision_s, req, witness)
        boxes = _extract_pixel_boxes(req, witness)

        receipt = {
            "schema_version": "1",
            "post_freeze": True,
            "label": "Live Patram 1.5 API (post-freeze)",
            "cached": False,
            "page_hash": page_hash,
            "request_id": req.request_id,
            "width": width,
            "height": height,
            "model": MODEL_NAME,
            "parsed_fields": canonical,
            "question_parser": (
                {"issues": parsed_info["issues"], "clarification_needed": parsed_info["clarification_needed"]}
                if parsed_info
                else None
            ),
            "decision": {
                "status": decision_s.status,
                "value": decision_s.value if decision_s.status == "ACCEPT" else None,
                "reasons": decision_s.reasons,
                "sources": decision_s.sources,
            },
            "rowsure_n": {
                "status": decision_n.status,
                "value": decision_n.value if decision_n.status == "ACCEPT" else None,
                "reasons": decision_n.reasons,
                "sources": decision_n.sources,
            },
            "reader_primary": read.primary,
            "pixel_boxes": boxes,
            "usage": usage,
            "latency_ms": round(elapsed_s * 1000),
            "remaining_calls": spend.remaining(),
        }
        spend.set_cached(cache_key, receipt)
        return JSONResponse(status_code=200, content=receipt)

    return app


app = create_app()
