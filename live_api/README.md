# RowSure Live API Proxy (Render Free)

Tiny FastAPI proxy that runs local Tesseract OCR, forwards one bounded image + frozen structured prompt to BharatGen `patram1.5-7B`, and verifies the output with frozen `S` + `RowSure+N`.

## Endpoints
- `GET /health` — zero-inference health & remaining budget check (`remaining_calls`, `max_calls`, `enabled`).
- `POST /verify` — accepts PNG/JPG (≤ 5 MB) + canonical fields or English/Hindi/Hinglish `question`; returns structured Decision JSON with pixel boxes. No raw image bytes are echoed or retained.

## 4-Step Render Free Deployment
1. **Push branch:** Ensure `live_api/` is on GitHub (`demo-v2-live-api` or `main`).
2. **Create Blueprint / Web Service:** In Render Dashboard, click **New → Blueprint** (or **New → Web Service** with Docker runtime pointing to `live_api/Dockerfile` and repo root as context), select **Free** plan.
3. **Set secret env var:** Add `BHARATGEN_API_KEY` in Render **Environment** settings (never commit it). Keep `MAX_JUDGE_CALLS=200`, `LIVE_API_ENABLED=true`, and `CORS_ORIGINS=https://rowsure.github.io`.
4. **Plug URL into `site/`:** Copy your deployed `https://<service>.onrender.com` URL and set `LIVE_API_URL` in `scripts/demo.html` (or `site/index.html` / `window.ROWSURE_LIVE_API_URL`), then rebuild `site/` with `python -B scripts/build_demo.py`.
