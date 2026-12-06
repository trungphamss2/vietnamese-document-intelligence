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

- [ ] **Milestone 06: Contextual Compression, Guardrails & Evaluation**

  - [x] Preparation: per-request LLM token/call tracking, 47-question evaluation set with anchor-based evidence, `scripts/evaluate_rag.py` harness with optional RAGAS metrics
  - [x] Baseline measurement of the Milestone 05 pipeline against a real LLM (47 questions, 97.9% correct behaviour, 2026-12-06)
  - [x] Sentence-level contextual compression for retrieved chunks (off by default; LLM evaluation pending)
  - [x] Numeric grounding guardrail: numbers in answers must be backed by cited evidence (off by default; LLM evaluation pending)
  - [x] Fixes for the two baseline multi-hop misses: self-contained follow-up queries and short-tail chunk merging (off by default; LLM evaluation pending)
  - [ ] Further hallucination guardrails (claim-level factuality checking)
  - [ ] Automated RAG evaluation pipeline using RAGAS (TruLens deferred unless needed)

- [ ] **Milestone 07: Scalable Asynchronous Queue & Distributed Processing** *(in progress)*

  - [x] Background indexing: `POST /documents/index/async` returns a job id at once, `GET /jobs/{job_id}` reports status, stage, queue position, result or error (see [API.md](API.md)). One in-process worker runs jobs in order (OCR is not thread-safe, the GPU is shared), with a bounded queue (HTTP 429 when full). Checked end to end on 2026-12-06 on an isolated collection: a scanned PDF ran 77.7 s in the background while the upload request returned in under 15 s, and a DOCX submitted next waited 77.3 s in the queue, then ran in 0.3 s
  - [x] Web UI uploads through background jobs and shows progress
  - [ ] Jobs survive a restart (persisted job store); today a restart forgets queued and finished jobs
  - [ ] External queue (Celery or RQ with Redis) and workers in separate processes or machines; the job manager depends only on one callable per job so it can be swapped behind the same API. Celery has no official Windows support, which is why the first version runs in-process
  - [ ] Job completion webhooks and batch upload of many documents

- [ ] **Milestone 09: Web UI & Free Public Access** *(in progress)*

  - [x] Static web UI served by FastAPI at `/ui`: question answering with citations, document upload, listing (`GET /documents`) and deletion; API key kept per browser tab
  - [x] Public access through a Cloudflare quick tunnel from this machine (no rented hosting; see [SETUP.md](SETUP.md))
  - [ ] Fixed address on a personal domain through a named Cloudflare tunnel
  - [x] Background indexing so scanned uploads are not cut off by the tunnel's ~100 s request limit (Milestone 07)

- [ ] **Milestone 08: Production Observability, Tracing & Containerized Deployment**

  - Full Docker containerization with multi-stage production builds
  - OpenTelemetry distributed tracing and Prometheus/Grafana metrics
  - Automated CI/CD pipeline with GitHub Actions and security scanning
