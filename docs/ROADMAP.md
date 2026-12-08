# Roadmap

- [x] **Milestone 01: Multi-Format Document Parsing Pipeline & REST API**

  - Modular parser architecture for PDF, DOCX, and XLSX
  - Chunked streaming upload validation (20 MB ceiling)
  - Unified JSON Pydantic response schema

- [x] **Milestone 02: Vietnamese OCR & Layout Processing**

  - PaddleOCR PP-OCRv6 integration with Vietnamese recognition
  - Per-page hybrid text versus scanned page routing
  - 2-column reading order and tabular matrix reconstruction

- [x] **Milestone 03: Text Chunking, BGE-M3 Embedding & Qdrant Vector Store**

  - Structure-aware and table-aware intelligent text chunking
  - Dense multilingual embeddings using BAAI/bge-m3 with FP16 CUDA acceleration
  - Persistent Qdrant vector database integration with upsert, deduplication, search, and delete
  - Hardware VRAM benchmarking on NVIDIA RTX 3050 6GB Laptop GPU

- [x] **Milestone 04: Hybrid Retrieval & Cross-Encoder Reranking**

  - Sparse lexical indexing with `PositiveBM25Okapi`, Vietnamese NFC tokenization, and atomic JSON persistence
  - Reciprocal Rank Fusion (RRF) with chunk-level deduplication combining dense and sparse retrieval
  - Cross-Encoder reranking (`BAAI/bge-reranker-v2-m3`) with FP16 CUDA acceleration, OOM recovery, and CPU fallback
  - `POST /search/hybrid` API endpoint and synchronized BM25 index updates on document indexing and deletion

- [x] **Milestone 05: Agentic RAG Pipeline with LangGraph & Multi-Hop Reasoning**

  - Query complexity routing (`simple` vs `multi_hop`) and bounded multi-hop sub-query decomposition
  - `StateGraph` orchestration with conditional edges, `StructuredTool` wrapper for M04 `HybridSearchService`, and deduplicated evidence aggregation
  - Configurable OpenAI-compatible and local vLLM client (`httpx`) with prompt-injection XML delimiters, verified citations, and explicit insufficient-evidence handling
  - `POST /rag/query` REST endpoint with HTTP `400`/`502`/`504` error handling and zero chain-of-thought leakage

- [x] **Milestone 06: Contextual Compression, Guardrails & Evaluation**

  - [x] Preparation: per-request LLM token/call tracking, 47-question evaluation set with anchor-based evidence, `scripts/evaluate_rag.py` harness with optional RAGAS metrics
  - [x] Baseline measurement of the Milestone 05 pipeline against a real LLM (47 questions, 97.9% correct behaviour, 2026-12-06)
  - [x] Sentence-level contextual compression for retrieved chunks (off by default; LLM evaluation pending)
  - [x] Numeric grounding guardrail: numbers in answers must be backed by cited evidence (off by default; LLM evaluation pending)
  - [x] Fixes for the two baseline multi-hop misses: self-contained follow-up queries and short-tail chunk merging (off by default; LLM evaluation pending)
  - [x] Automated evaluation pipeline: `scripts/evaluate_rag.py` scores every question deterministically and adds RAGAS metrics with `--ragas` (TruLens not needed). The RAGAS metrics themselves have not been run yet
  - Closed on 2026-12-07 without re-running the evaluation, by the owner's decision (the free LLM quota is 50 requests/day). Compression, the numeric guardrail and the multi-hop fixes therefore stay **off by default and unmeasured** against a real LLM; claim-level factuality checking moved to [Future work](#future-work)

- [x] **Milestone 07: Asynchronous Indexing Queue**

  - [x] Background indexing: `POST /documents/index/async` returns a job id at once, `GET /jobs/{job_id}` reports status, stage, queue position, result or error (see [API.md](API.md)). One in-process worker runs jobs in order (OCR is not thread-safe, the GPU is shared), with a bounded queue (HTTP 429 when full). Checked end to end on 2026-12-06 on an isolated collection: a scanned PDF ran 77.7 s in the background while the upload request returned in under 15 s, and a DOCX submitted next waited 77.3 s in the queue, then ran in 0.3 s
  - [x] Web UI uploads through background jobs and shows progress
  - [x] Job states survive a restart: SQLite job store (`INDEX_JOB_STORE_PATH`). A job that a restart cut off is reported failed with status 503 and must be uploaded again; it is not resumed
  - [x] Batch upload in the web UI: several files are queued at once, each with its own status, and a failed file does not stop the others
  - External queue workers and webhooks moved to [Future work](#future-work)

- [x] **Milestone 09: Web UI & Free Public Access**

  - [x] Static web UI served by FastAPI at `/ui`: question answering with citations, document upload, listing (`GET /documents`) and deletion; API key kept per browser tab
  - [x] Public access through a Cloudflare quick tunnel from this machine (no rented hosting; see [SETUP.md](SETUP.md))
  - [x] Models of the question path preload in the background at server start (`PRELOAD_MODELS_ON_STARTUP`), so the first question no longer waits ~70 s
  - [x] Named Cloudflare tunnel for a fixed address documented in [SETUP.md](SETUP.md); it needs a domain on Cloudflare, which is the owner's step, and has not been run
  - [x] Background indexing so scanned uploads are not cut off by the tunnel's ~100 s request limit (Milestone 07)
  - [x] Web UI redesign (2026-12-08): pages with their own address (Hỏi đáp, Tìm kiếm, Tài liệu, Hoạt động, Tổng quan hệ thống), conversation history in the browser with Markdown export, a question scope per document, a hybrid search explorer that shows each hit's vector/BM25/rerank ranks without using the LLM, a document panel with the indexed text (`GET /documents/{document_id}/chunks`), a job list (`GET /jobs`), API traffic from `/metrics`, and a command palette (`Ctrl K`)
  - [x] Streamed answers (2026-12-08): `POST /rag/query/stream` sends each LangGraph step as a Server-Sent Event and the answer text while the LLM writes it (`RAG_STREAMING_ENABLED`, `RAG_STREAM_ANSWER_TOKENS`); the web UI shows the steps live and keeps them with the answer. Checked with scripted LLMs and a mock provider stream; not yet against the real provider

- [x] **Milestone 08: Observability & Containerized Deployment**

  - [x] Multi-stage CPU `Dockerfile` and `docker-compose.yml` (API + its own Qdrant, volumes for models and state; `.env` read at run time, never copied into the image). Checked on 2026-12-07: image 4.5 GB on disk (1.03 GB compressed); with the model weights already on disk the stack was healthy in 21 s and preloaded the models in 16.3 s on CPU; a DOCX indexed through a background job (13 chunks, 11.1 s), a hybrid search ran dense + BM25 + reranking (16.8 s on CPU), a finished job was still reported after `docker compose restart api`, and requests without the key got 401
  - [x] Prometheus metrics at `GET /metrics` (`METRICS_ENABLED`): requests and latency by route template, indexing jobs finished, their duration and the queue length (see [API.md](API.md))
  - [x] Application logs reach the console (`LOG_LEVEL`); before, every INFO message of the app was dropped under uvicorn
  - [x] GitHub Actions CI: pyflakes, the test suite without model weights against a Qdrant service container, and a Docker build. The same model-free suite passed inside the Linux image on 2026-12-07 (229 passed, 26 skipped). The first GitHub Actions run (commit `bbeeb80`, 2026-12-08) passed both jobs
  - OpenTelemetry tracing, Grafana dashboards, a GPU image and image security scanning moved to [Future work](#future-work)

## Future work

- **Claim-level factuality checking** (M06): verify each sentence of an answer against its cited evidence, not only numbers. Needs an LLM judge or an NLI model and a real-LLM evaluation budget.
- **Measure compression and the guardrails with a real LLM** (M06): run `scripts/evaluate_rag.py` with them on, then decide the defaults.
- **External queue** (M07): Celery or RQ with Redis, workers in separate processes or machines. The job manager depends only on one callable per job, so it can be swapped behind the same API. Not done because Celery has no official Windows support and RQ needs `fork`; one GPU and one OCR engine also make parallel workers of little use on this machine.
- **Job completion webhooks** (M07): the web UI polls `GET /jobs/{job_id}`, which is enough for one user.
- **Resuming interrupted jobs** (M07): today they are reported failed and uploaded again; resuming needs the uploaded file kept on disk.
- **OpenTelemetry tracing and Grafana dashboards** (M08): `/metrics` already gives Prometheus the request and job numbers.
- **GPU Docker image** (M08): CUDA wheels of PyTorch and `paddlepaddle-gpu` plus the NVIDIA Container Toolkit; only the CPU image exists.
- **Security scanning in CI** (M08): dependency audit (`pip-audit`) and image scanning (Trivy).
