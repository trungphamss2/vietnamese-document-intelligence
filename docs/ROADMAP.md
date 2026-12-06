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

- [ ] **Milestone 07: Scalable Asynchronous Queue & Distributed Processing**

  - Background asynchronous task workers via Celery and Redis
  - Document ingestion job status tracking and webhook notifications
  - Batch document processing queue for large enterprise backlogs

- [ ] **Milestone 09: Web UI & Free Public Access** *(in progress)*

  - [x] Static web UI served by FastAPI at `/ui`: question answering with citations, document upload, listing (`GET /documents`) and deletion; API key kept per browser tab
  - [x] Public access through a Cloudflare quick tunnel from this machine (no rented hosting; see [SETUP.md](SETUP.md))
  - [ ] Fixed address on a personal domain through a named Cloudflare tunnel
  - [ ] Background indexing so scanned uploads are not cut off by the tunnel's ~100 s request limit (depends on Milestone 07)

- [ ] **Milestone 08: Production Observability, Tracing & Containerized Deployment**

  - Full Docker containerization with multi-stage production builds
  - OpenTelemetry distributed tracing and Prometheus/Grafana metrics
  - Automated CI/CD pipeline with GitHub Actions and security scanning
