# Development

## Project Structure

```text
vietnamese-document-intelligence/
├── app/
│   ├── api/
│   │   ├── security.py               # Optional X-API-Key authentication dependency
│   │   ├── static_files.py           # Web UI file serving with Cache-Control: no-cache
│   │   ├── uploads.py                # Shared chunked upload reader (size limit, empty-file check)
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── documents.py          # POST /documents/parse
│   │   │   ├── indexing.py           # POST /documents/index, /search/vector, /search/hybrid, GET /documents, DELETE /documents/{id}
│   │   │   ├── jobs.py               # POST /documents/index/async, GET /jobs/{job_id} (M07 background indexing)
│   │   │   └── rag.py                # POST /rag/query (Milestone 05 Agentic RAG)
│   │   └── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                 # Pydantic Settings & environment variables
│   │   ├── exceptions.py             # Custom domain exceptions & HTTP error mappings
│   │   ├── hf_cache.py               # Offline lookup of complete cached Hugging Face model snapshots
│   │   └── metrics.py                # Prometheus metrics and request-timing middleware (M08)
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── chunk.py                  # TextChunk, SearchRequest/Response, HybridSearchRequest/Response
│   │   ├── document.py               # DocumentSegment, DocumentParseResponse, HealthResponse
│   │   ├── jobs.py                   # IndexJobResponse, JobStatus, JobError (M07)
│   │   └── rag.py                    # RAGQueryRequest, RAGCitation, RAGExecutionMetadata, RAGQueryResponse
│   ├── services/
│   │   ├── __init__.py               # Service layer exports
│   │   ├── agentic_rag_graph.py      # LangGraph StateGraph workflow, nodes & conditional routing (M05)
│   │   ├── answer_guardrails.py      # Numeric grounding check of generated answers (M06)
│   │   ├── context_compressor.py     # Reranker-based sentence/row compression of evidence (M06)
│   │   ├── agentic_rag_service.py    # High-level Agentic RAG service decoupled from FastAPI routes (M05)
│   │   ├── bm25_service.py           # BM25 sparse retrieval, Vietnamese NFC tokenizer & persistence (M04)
│   │   ├── document_parser.py        # Unified ingestion coordinator for PDF, DOCX, XLSX
│   │   ├── document_router.py        # Per-page native vs OCR routing analysis
│   │   ├── embedding_service.py      # BGE-M3 FP16 inference, adaptive batching, CPU fallback
│   │   ├── hybrid_search_service.py  # Dense + BM25 + RRF fusion + Reranking orchestrator (M04)
│   │   ├── index_jobs.py             # In-process bounded job queue with one worker thread (M07)
│   │   ├── indexing_pipeline.py      # Parse, chunk, embed, store one document (sync route and jobs)
│   │   ├── layout_processor.py       # 2-column reading order, bounding boxes, table reconstruction
│   │   ├── llm_service.py            # Configurable OpenAI-compatible / local vLLM HTTPX client (M05)
│   │   ├── ocr_engine.py             # PaddleOCR Vietnamese inference engine
│   │   ├── rag_events.py             # Progress events of one RAG request for POST /rag/query/stream (M09)
│   │   ├── rag_tools.py              # LangGraph StructuredTool wrapping M04 HybridSearchService (M05)
│   │   ├── reranker_service.py       # BAAI/bge-reranker-v2-m3 FP16 Cross-Encoder & OOM fallback (M04)
│   │   ├── text_chunker.py           # Intelligent structure-aware and table-aware chunker
│   │   ├── vector_store.py           # Qdrant client wrapper (upsert, search, deduplication, delete)
│   │   └── warmup.py                 # Background model preloading at server start (M09)
│   ├── evaluation/
│   │   ├── __init__.py
│   │   ├── rag_eval.py               # Q&A evaluation set schema, anchor-based evidence matching, deterministic scoring
│   │   └── ragas_metrics.py          # Optional LLM-judged RAGAS metrics (faithfulness, context recall, factual correctness)
│   ├── web/                          # Static web UI served at /ui: index.html, style.css, app.js (entry)
│   │   └── js/                       # ES modules: core (API, helpers), shell (routing, palette), chat, search, documents, upload, activity, system
│   ├── __init__.py
│   └── main.py                       # FastAPI application entrypoint and middleware
├── data/
│   ├── ground_truth/                 # OCR CER/WER ground truth + rag_eval_dataset.json (47-question RAG evaluation set)
│   ├── metadata/                     # dataset_manifest.json (10 synthetic demo documents)
│   ├── processed/                    # Runtime processed outputs (.gitkeep)
│   ├── raw/                          # 10 synthetic demo documents
│   │   ├── docx/                     # Corporate policy and AI proposal DOCX files
│   │   ├── pdf/                      # Scanned VAT invoices, handover records, multi-column PDFs
│   │   └── xlsx/                     # Budget and HR tracking spreadsheets
│   ├── evaluation_report.json        # Milestone 02 OCR evaluation results
│   ├── evaluation_report.md          # Milestone 02 OCR evaluation summary
│   ├── hybrid_retrieval_report.json  # Milestone 04 four-way retrieval benchmark results
│   ├── hybrid_retrieval_report.md    # Milestone 04 four-way retrieval benchmark summary
│   ├── semantic_search_report.json   # Milestone 03 semantic search retrieval report
│   ├── semantic_search_report.md     # Milestone 03 semantic search markdown breakdown
│   └── vram_benchmark_report.json    # Milestone 03 RTX 3050 6GB VRAM grid benchmark data
├── scripts/
│   ├── benchmark_vram.py             # GPU VRAM and latency grid benchmark runner
│   ├── evaluate_ocr.py               # CER/WER/latency evaluation script for OCR
│   ├── evaluate_retrieval_m04.py     # Milestone 04 four-way retrieval & latency benchmark script
│   ├── evaluate_rag.py               # End-to-end Agentic RAG evaluation (deterministic + optional RAGAS metrics)
│   ├── evaluate_search.py            # 16-query semantic search benchmark runner
│   ├── generate_demo_dataset.py      # Reproducible synthetic dataset generator
│   ├── index_demo_dataset.py         # Index the demo documents into Qdrant + BM25 (same chunk_ids in both)
│   └── validate_demo_dataset.py      # Demo dataset integrity and constraint validator
├── tests/
│   ├── __init__.py
│   ├── test_agentic_rag.py           # LangGraph routing, multi-hop tools, citations & /rag/query API (M05)
│   ├── test_answer_guardrails.py     # Numeric grounding guardrail and its regeneration loop (M06)
│   ├── test_bm25.py                  # BM25 indexing, persistence, Vietnamese tokenization & deletion
│   ├── test_chunking.py              # Intelligent chunking & table header preservation
│   ├── test_context_compression.py   # Contextual compression units, fallbacks & LangGraph wiring (M06)
│   ├── test_document_parser.py       # Native PDF, DOCX, XLSX parsing
│   ├── test_documents_api.py         # /documents/parse endpoints & validation
│   ├── test_embedding.py             # BGE-M3 FP16, CPU fallback, numerical consistency
│   ├── test_evaluate_rag_script.py   # Offline tests for scripts/evaluate_rag.py and the RAGAS adapter
│   ├── test_hybrid_search.py         # RRF fusion, deduplication & /search/hybrid API
│   ├── test_index_job_store.py       # Job states persisted across restarts (SQLite job store, M07)
│   ├── test_index_jobs.py            # Background indexing jobs, queue limit & /jobs API (M07)
│   ├── test_indexing_api.py          # /documents/index, /search/vector, delete
│   ├── test_llm_usage.py             # Per-request LLM call and token usage tracking
│   ├── test_ocr_pipeline.py          # OCR detection, layout, 2-column, routing
│   ├── test_rag_eval.py              # RAG evaluation set validation and scoring
│   ├── test_rag_streaming.py         # Streamed answers: progress events, answer tokens, POST /rag/query/stream (M09)
│   ├── test_metrics.py               # Prometheus metrics at GET /metrics (M08)
│   ├── test_reranker.py              # Cross-Encoder reranking, GPU lock & OOM recovery
│   ├── test_regressions_audit.py     # Regression tests for the code-audit fixes (chunking, layout, delete, config, thread safety)
│   ├── test_vector_store.py          # Qdrant collection, upsert, filter, delete
│   ├── test_startup_preload.py       # Model preloading at server start (M09)
│   ├── test_web_ui.py                # Web UI page, its JS modules, caching headers, root redirect and GET /documents (M09)
│   └── test_workspace_api.py         # GET /documents/{id}/chunks and GET /jobs used by the web UI (M09)
├── .github/workflows/ci.yml          # CI: lint, tests without model weights, Docker build (M08)
├── .dockerignore                     # Keeps .env, .venv, caches and runtime state out of the image
├── .env.example                      # Configuration template
├── Dockerfile                        # CPU image of the API, multi-stage (M08)
├── docker-compose.yml                # API + Qdrant with their own volumes (M08)
├── .gitignore                        # Git exclusions (caches, virtual environments, large binaries)
├── README.md                         # Project overview, results and quick start
├── docs/                             # Setup, configuration, API, benchmarks, RAG evaluation, development, roadmap
├── requirements-eval.txt             # Optional evaluation extras (ragas)
└── requirements.txt                  # Python dependencies
```

## Testing

The repository maintains automated test suites across parser units, OCR vision processing, chunking logic, embedding resilience, and API integration.

### Run Full Test Suite

```powershell
pytest -v
```

### Without model weights (CI)

```bash
VIETDOC_TESTS_WITHOUT_MODELS=1 HF_HUB_OFFLINE=1 .venv/Scripts/python.exe -m pytest -q -rs
```

`tests/conftest.py` then replaces the BGE-M3, reranker and PaddleOCR constructors: a test that would load real weights (~5 GB) is skipped with the reason "needs model weights" instead of downloading them. Everything else still runs, including the Qdrant tests. GitHub Actions (`.github/workflows/ci.yml`) runs pyflakes and the suite this way against a Qdrant service container, and builds the Docker image; it does not push the image anywhere. Run the full suite locally before a release, since the skipped tests are the ones that check the models themselves.

### Run Tests by Functional Module

```powershell
# 1. Document Parsing Pipeline (Milestone 01)
pytest -v tests/test_document_parser.py
pytest -v tests/test_documents_api.py

# 2. Vietnamese OCR & Layout Routing (Milestone 02)
pytest -v tests/test_ocr_pipeline.py

# 3. Text Chunking & Table Preservation (Milestone 03)
pytest -v tests/test_chunking.py

# 4. BGE-M3 Embedding & Fallback (Milestone 03)
pytest -v tests/test_embedding.py

# 5. Qdrant Vector Store CRUD (Milestone 03)
pytest -v tests/test_vector_store.py

# 6. Indexing & Vector Search API (Milestone 03)
pytest -v tests/test_indexing_api.py

# 7. BM25 Sparse Retrieval & Persistence (Milestone 04)
pytest -v tests/test_bm25.py

# 8. Cross-Encoder Reranking & OOM Recovery (Milestone 04)
pytest -v tests/test_reranker.py

# 9. Hybrid Search Fusion & API (Milestone 04)
pytest -v tests/test_hybrid_search.py

# 10. Agentic RAG Workflow & API (Milestone 05)
pytest -v tests/test_agentic_rag.py

# 11. Code-audit regression tests
pytest -v tests/test_regressions_audit.py

# 12. RAG evaluation set, scoring and LLM usage tracking (Milestone 06 preparation)
pytest -v tests/test_rag_eval.py tests/test_evaluate_rag_script.py tests/test_llm_usage.py

# 13. Contextual compression and numeric guardrail (Milestone 06)
pytest -v tests/test_context_compression.py tests/test_answer_guardrails.py

# 14. Web UI and document listing (Milestone 09)
pytest -v tests/test_web_ui.py tests/test_workspace_api.py tests/test_rag_streaming.py tests/test_startup_preload.py

# 15. Background indexing jobs (Milestone 07)
pytest -v tests/test_index_jobs.py tests/test_index_job_store.py

# 16. Prometheus metrics (Milestone 08)
pytest -v tests/test_metrics.py
```

> [!NOTE]
> `tests/test_vector_store.py` and the live-Qdrant tests in `tests/test_indexing_api.py` require a running Qdrant instance on `localhost:6333`. The M05 tests in `tests/test_agentic_rag.py` use deterministic mocked LLM and hybrid-search components so they run offline without external LLM API keys. Full regression suite verification (`pytest -q`): **283 passed** across all 24 test modules in 3 min 5 s (2026-12-08) with Qdrant running on `localhost:6333`. Without model weights (`VIETDOC_TESTS_WITHOUT_MODELS=1`): 259 passed, 24 skipped in 37 s on Windows (2026-12-08); inside the Linux Docker image (2026-12-07, before the web UI redesign and streaming added 28 tests) 229 passed, 26 skipped (`ragas` not installed there).
