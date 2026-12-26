"""One-call smoke test against BharatGen Vision API using BHARATGEN_API_KEY from env."""

from __future__ import annotations

import base64
import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PAGE = ROOT / "release/replay/phase4/pages/eval-1-1-clean.png"
PROMPT_PATH = ROOT / "prompts/block_json.txt"
API_URL = os.environ.get("BHARATGEN_API_URL", "https://api-fnvaqy8u.bharatgen.com/v1/chat/completions")
MODEL = "patram1.5-7B"


def main() -> int:
    api_key = os.environ.get("BHARATGEN_API_KEY", "").strip()
    if not api_key:
        print("ERROR: BHARATGEN_API_KEY environment variable is not set.", file=sys.stderr)
        return 1

    task = {
        "mode": "specific",
        "table_title": "Evaluation fee table",
        "programme": "UG",
        "row": "Residence charge",
        "column": "Plan C",
        "basis": "semester",
        "currency": "INR",
        "question": None,
    }
    prompt = PROMPT_PATH.read_text(encoding="utf-8").replace(
        "{task_json}", json.dumps(task, ensure_ascii=False)
    )
    b64 = base64.b64encode(SAMPLE_PAGE.read_bytes()).decode("ascii")
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    {"type": "text", "text": prompt},
                ],
            }
        ],
        "temperature": 0.0,
        "max_tokens": 512,
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    t0 = time.perf_counter()
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(API_URL, json=payload, headers=headers)
    latency_ms = round((time.perf_counter() - t0) * 1000)

    print(f"HTTP status: {resp.status_code}")
    print(f"Latency: {latency_ms} ms")
    body = resp.json()
    usage = body.get("usage", {})
    print(f"Usage tokens: {json.dumps(usage)}")
    choices = body.get("choices") or []
    content = choices[0]["message"]["content"] if choices else ""
    print(f"Parsed answer: {content}")
    return 0 if resp.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
