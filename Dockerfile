# Vietnamese Document Intelligence API (Milestone 08): CPU image.
# Model weights (BGE-M3, reranker, PaddleOCR, ~5 GB) are not baked in: they download on first use into the
# /models volume, so the image stays small and a model update needs no rebuild. See docs/SETUP.md.

# ---------- build stage: resolve and install the Python dependencies into a venv ----------
FROM python:3.13-slim AS build

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# CPU wheels of PyTorch first (the default index would pull the multi-GB CUDA build), then the rest.
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
RUN pip install --index-url "$TORCH_INDEX_URL" torch torchvision torchaudio
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------- runtime stage: slim base + the venv + the application ----------
FROM python:3.13-slim AS runtime

# Shared libraries OpenCV and PaddlePaddle load at import time
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /models /app/state \
    && chown app:app /models /app/state

COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY app ./app
COPY scripts ./scripts
COPY data/raw ./data/raw
COPY data/ground_truth ./data/ground_truth

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/models/huggingface \
    PADDLE_CACHE_DIR=/models/paddlex \
    PADDLE_HOME_DIR=/models/paddle \
    BM25_STORAGE_PATH=/app/state/bm25_index.json \
    INDEX_JOB_STORE_PATH=/app/state/index_jobs.sqlite3 \
    EMBEDDING_DEVICE=cpu \
    RERANKER_DEVICE=cpu

USER app
VOLUME ["/models", "/app/state"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

# One worker: the models, the OCR lock and the indexing queue live in this one process.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
