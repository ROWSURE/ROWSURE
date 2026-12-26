FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    libtesseract-dev \
    libleptonica-dev \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY live_api/requirements.txt /app/live_api/requirements.txt
RUN pip install --no-cache-dir -r /app/live_api/requirements.txt

COPY src /app/src
COPY configs /app/configs
COPY prompts /app/prompts
COPY post_freeze /app/post_freeze
COPY live_api /app/live_api

ENV PYTHONPATH=/app:/app/src
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata
ENV MAX_JUDGE_CALLS=200
ENV LIVE_API_ENABLED=true
ENV CORS_ORIGINS=https://rowsure.github.io

EXPOSE 8000
CMD ["uvicorn", "live_api.app:app", "--host", "0.0.0.0", "--port", "8000"]
