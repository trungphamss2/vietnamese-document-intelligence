# Vietnamese Document Intelligence & RAG Platform

![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-3776AB?logo=python&logoColor=white)![Qdrant](https://img.shields.io/badge/Qdrant-1.20.2-DC382D?logo=qdrant&logoColor=white)![BGE-M3](https://img.shields.io/badge/Embedding-BAAI%2Fbge--m3-blue)![PaddleOCR](https://img.shields.io/badge/OCR-PaddleOCR%20PP--OCRv6-orange)![PyTorch](https://img.shields.io/badge/PyTorch-2.6.0%2Bcu124-EE4C2C?logo=pytorch&logoColor=white)A modular, production-oriented document processing, OCR, layout extraction, chunking, and semantic vector retrieval platform engineered specifically for complex Vietnamese documents (PDF, DOCX, XLSX, and scanned image documents).

The platform powers Retrieval-Augmented Generation (RAG) and Document Intelligence workflows by converting unstructured documents into structured JSON segments, high-density vector representations, and searchable vector database indices with hardware-conscious GPU optimization.

---

## 1. Project Overview

Vietnamese business and technical documents present distinct engineering challenges: diacritical marks, tone placement (UTF-8 NFC), complex multi-column layouts, mixed digital/scanned pages in a single PDF, multi-sheet financial workbooks, and embedded tabular structures.

This repository provides an end-to-end, modular pipeline that:

1. **Ingests and Validates** heterogeneous document formats (`.pdf`, `.docx`, `.xlsx`) with size and integrity guards.
2. **Intelligently Routes** pages: digital pages with native text layers are parsed with zero overhead via PyMuPDF, while scanned image pages are routed to a Vietnamese-optimized deep learning OCR engine (PaddleOCR PP-OCRv6).
3. **Reconstructs Layout and Tables**: detects reading order across multi-column documents and reconstructs tabular structures into structured matrix data and Markdown tables.
4. **Performs Intelligent Chunking**: divides documents into contextually intact segments respecting headings, paragraphs, and table boundaries, preserving headers across table row splits.
5. **Generates Dense Vectors with BGE-M3**: computes 1024-dimensional normalized embeddings with FP16 half-precision optimization tailored for RTX 3050 6GB Laptop GPU.
6. **Indexes into Qdrant & BM25**: stores vectors and rich metadata payloads in a persistent Qdrant vector database collection alongside a synchronized BM25 sparse lexical index for document lifecycle management.
7. **Performs Hybrid Retrieval & Reranking**: combines BGE-M3 dense search and BM25 sparse retrieval via Reciprocal Rank Fusion (RRF), then optionally reranks candidates using `BAAI/bge-reranker-v2-m3`.
8. **Executes Agentic RAG with LangGraph**: classifies query complexity (`simple` vs `multi_hop`), decomposes multi-hop questions, invokes M04 Hybrid Search as a `StructuredTool`, aggregates deduplicated evidence, and generates citation-verified Vietnamese answers via OpenAI-compatible or local vLLM models.

### Project Status

| Milestone | Objective | Status |
| --- | --- | --- |
| **Milestone 01** | Multi-Format Document Parsing Pipeline & REST API | **COMPLETED** |
| **Milestone 02** | Vietnamese OCR, Per-Page Routing & Layout Processing | **COMPLETED** |
| **Milestone 03** | Intelligent Chunking, BGE-M3 FP16 Embedding & Qdrant | **COMPLETED** |
| **Milestone 04** | Hybrid Retrieval (Dense Vector + BM25) & Cross-Encoder Reranking | **COMPLETED** |
| **Milestone 05** | Agentic RAG Pipeline with LangGraph & Multi-Hop Reasoning | **COMPLETED** |
| **Milestone 06** | Contextual Compression, Guardrails & Evaluation (RAGAS / TruLens) | *In progress* |
| **Milestone 07** | Scalable Asynchronous Queue & Distributed Processing (Redis / Celery) | *Upcoming* |
| **Milestone 08** | Production Observability, Tracing & Containerized Deployment | *Upcoming* |

---

## 2. Key Features

- **Per-Page Hybrid Routing**: Automatically detects scanned versus digital pages within the same PDF. Avoids unnecessary OCR compute on digital text layers while ensuring scanned pages are fully transcribed.
- **Vietnamese Deep Learning OCR**: Powered by PaddleOCR PP-OCRv6 with angle classification (`PP-LCNet_x1_0_textline_ori`), text line detection (`PP-OCRv6_medium_det`), and Vietnamese multi-lingual recognition (`PP-OCRv6_medium_rec`).
- **Structure-Aware Layout Engine**: Resolves reading order for 2-column documents, classifies content into `heading`, `paragraph`, and `table`, and captures bounding boxes and confidence scores.
- **Table-Aware Intelligent Chunking**: Divides documents while maintaining semantic hierarchy. Table rows are chunked with repeated column headers to prevent context loss in vector spaces.
- **Hardware-Optimized BGE-M3 Embeddings**: Configured for NVIDIA GeForce RTX 3050 6GB. Uses FP16 precision, length-based sorting, dynamic batch halving with CUDA Out-Of-Memory (OOM) recovery, and automatic CPU fallback.
- **Persistent Qdrant Vector DB**: Full CRUD lifecycle support—upsert, metadata filtering, similarity search via Cosine metric, deterministic deduplication on re-indexing, and document deletion.
- **BM25 Sparse Retrieval**: Vietnamese-aware tokenization, Unicode NFC normalization, keyword indexing via `PositiveBM25Okapi` (Lucene smooth IDF), atomic JSON index persistence, and synchronization with Qdrant on document indexing and deletion.
- **Hybrid Search**: Combines BGE-M3 Dense Retrieval and BM25 Sparse Retrieval using Reciprocal Rank Fusion (RRF), including chunk-level candidate deduplication and rank/score provenance tracking.
- **Cross-Encoder Reranking**: Integrates `BAAI/bge-reranker-v2-m3` for query-document relevance scoring, with FP16 half-precision on CUDA, shared GPU inference locking (`_GPU_INFERENCE_LOCK`), dynamic batch-halving OOM recovery, and automatic CPU fallback.
- **LangGraph Agentic RAG & Multi-Hop Routing**: Stateful `StateGraph` orchestration classifying `simple` vs `multi_hop` queries, decomposing complex questions without splitting simple ones, calling M04 Hybrid Search via a `StructuredTool`, deduplicating chunks across sub-queries, enforcing bounded iterations/tool budgets, and verifying source citations (`filename`, `page`, `chunk_id`).
- **Prompt-Injection-Hardened Grounded Generation**: Configurable OpenAI-compatible & local vLLM LLM client (`httpx`) wrapping document chunks in untrusted XML delimiters, refusing unsupported claims with explicit `insufficient_evidence` responses, and omitting private chain-of-thought.
- **Non-Blocking REST API**: FastAPI endpoints whose blocking work (OCR, embedding, reranking, LLM calls) runs in worker threads so the event loop stays responsive, chunked streaming upload validation (20 MB ceiling) on every upload route, typed Pydantic v2 schemas, and standard HTTP error codes (400, 401, 413, 415, 422, 500, 502, 504).
- **Optional API-Key Authentication**: set `API_KEY` to require an `X-API-Key` header on every route except `/health`; constant-time comparison, configurable CORS (`CORS_ALLOW_ORIGINS`), and a startup warning when auth is disabled.

---

## 3. System Architecture

```mermaid
flowchart TD
    subgraph Ingestion["1. Document Ingestion Layer"]
        Client["Client Request<br/>(multipart/form-data)"] --> API["FastAPI Endpoints<br/>/documents/parse | /documents/index"]
        API --> Val["Guards & Validation<br/>(Extension, 20 MB Limit, 0-byte Check)"]
    end

    subgraph Extraction["2. Parsing & OCR Engine"]
        Val --> Router{"File Type Router"}
        Router -->|"DOCX / XLSX"| OfficeParsers["python-docx / openpyxl<br/>Paragraphs, Headings, Sheets, Tables"]
        Router -->|"PDF"| PDFRouter{"Per-Page Text Check"}
        PDFRouter -->|"Native Text Layer"| PyMuPDF["PyMuPDF Native Extraction<br/>High-throughput text & metadata"]
        PDFRouter -->|"Scanned / Image Page"| Paddle["VietnameseOCREngine<br/>PP-OCRv6 Det + Rec + Ori"]
        Paddle --> Layout["LayoutProcessor<br/>Reading Order (2-Col), BBox, Table Grid"]
        OfficeParsers --> UnifiedDoc["Unified Document Schema<br/>(DocumentParseResponse)"]
        PyMuPDF --> UnifiedDoc
        Layout --> UnifiedDoc
    end

    subgraph ChunkingEmbedding["3. Intelligent Chunking & Embedding"]
        UnifiedDoc --> Chunker["IntelligentTextChunker<br/>Heading, Paragraph & Table Header Preservation"]
        Chunker --> Chunks["TextChunk Segments<br/>(text, metadata, page, content_type)"]
        Chunks --> Embedder["EmbeddingService (BAAI/bge-m3)<br/>FP16 on CUDA / Length-based Batching / OOM Fallback"]
        Embedder --> Vectors["1024-dim Dense Vectors<br/>(L2 Normalized)"]
    end

    subgraph Indexing["4. Synchronized Index Storage & Deletion"]
        Vectors --> Qdrant["Qdrant Vector Database<br/>(Collection: vietnamese_documents)"]
        Chunks --> Qdrant
        Chunks --> BM25Index["BM25 Sparse Index<br/>(PositiveBM25Okapi, JSON Persistence)"]
        DeleteReq["DELETE /documents/{document_id}"] --> DelQdrant["Delete Points from Qdrant"]
        DeleteReq --> DelBM25["Delete Chunks from BM25 Index"]
        DelQdrant -.-> Qdrant
        DelBM25 -.-> BM25Index
    end

    subgraph Retrieval["5. Hybrid Retrieval, RRF & Cross-Encoder Reranking"]
        DenseQuery["POST /search/vector"] --> EmbedQueryDense["BGE-M3 Query Embedding"]
        EmbedQueryDense --> QdrantDense["Qdrant Cosine Search"]
        QdrantDense --> DenseResp["SearchResponse (Dense Baseline)"]

        HybridQuery["POST /search/hybrid"] --> EmbedQueryHybrid["BGE-M3 Query Embedding"]
        HybridQuery --> BM25Tok["Vietnamese NFC Tokenizer"]
        EmbedQueryHybrid --> DenseRet["Dense Retrieval (BGE-M3 + Qdrant)<br/>Top-N Candidates"]
        BM25Tok --> SparseRet["Sparse Retrieval (BM25 Index)<br/>Top-N Candidates"]
        DenseRet --> RRFFusion["RRF Fusion (k=60) & Deduplication<br/>(by chunk_id)"]
        SparseRet --> RRFFusion
        RRFFusion --> Reranker["Cross-Encoder Reranking<br/>(BAAI/bge-reranker-v2-m3, FP16 / CPU Fallback)"]
        Reranker --> HybridResp["Top-K Relevant Chunks<br/>(HybridSearchResponse)"]
    end

    subgraph AgenticRAG["6. Agentic RAG Workflow (LangGraph StateGraph)"]
        RAGQuery["POST /rag/query"] --> RouteNode["route_query<br/>(simple vs multi_hop decomposition)"]
        RouteNode --> RetrieveNode["retrieve<br/>(hybrid_document_search StructuredTool)"]
        RetrieveNode --> HybridResp
        HybridResp --> AggregateNode["aggregate_evidence<br/>(Deduplicate by chunk_id)"]
        AggregateNode -->|"evidence == empty"| InsuffNode["insufficient_evidence<br/>(Safe refusal)"]
        AggregateNode -->|"evidence > 0"| GenNode["generate_answer<br/>(OpenAI-compatible / vLLM, untrusted tags)"]
        GenNode --> ValidateNode["validate_answer<br/>(Verify cited_chunk_ids & grounding)"]
        ValidateNode -->|"retry_retrieve (within budget)"| RetrieveNode
        ValidateNode -->|"retry_generate (max 1)"| GenNode
        ValidateNode -->|"finalize"| RAGResp["RAGQueryResponse<br/>(answer, citations, metadata)"]
        InsuffNode --> RAGResp
    end
```

---

## 4. Technology Stack

| Component | Technology | Version | Purpose |
| --- | --- | --- | --- |
| **Web Framework** | FastAPI | 0.115+ | Asynchronous REST API and dependency injection |
| **ASGI Server** | Uvicorn | 0.34+ | High-concurrency production server |
| **Validation & Settings** | Pydantic / Pydantic-Settings | 2.10+ | Strict type validation, environment variable loading |
| **PDF Extraction** | PyMuPDF (`fitz`) | 1.25+ | High-throughput digital PDF text extraction |
| **Word Processing** | `python-docx` | 1.1+ | Extraction of headings, paragraphs, and tables |
| **Spreadsheet Processing** | `openpyxl` | 3.1+ | Multi-sheet parsing, date serialization, null handling |
| **OCR Framework** | PaddleOCR / PaddlePaddle | 3.7+ / 3.3.1 | Vietnamese deep learning text detection and recognition |
| **OCR Models** | PP-OCRv6 | v6 | `medium_det`, `medium_rec`, `textline_ori` |
| **Embedding Model** | BAAI/bge-m3 | \- | 1024-dimensional dense multilingual embeddings |
| **Sparse Retrieval** | `rank-bm25` (`PositiveBM25Okapi`) | 0.2.2+ | BM25 keyword indexing with Lucene smooth IDF |
| **Retrieval Fusion** | Reciprocal Rank Fusion (RRF) | \- | Rank-based fusion merging dense and sparse candidates |
| **Reranking Model** | BAAI/bge-reranker-v2-m3 | \- | Cross-Encoder joint query-document relevance scoring |
| **Embedding & Reranking Framework** | `sentence-transformers` | 3.0.0+ | BGE-M3 embedding & `CrossEncoder` FP16 inference |
| **Deep Learning Framework** | PyTorch (CUDA 12.4) | 2.6.0+cu124 | GPU-accelerated inference with FP16 support |
| **Agentic Orchestration** | `langgraph` / `langchain-core` | 1.0+ (tested 1.2.25) | `StateGraph` workflow, conditional routing, `StructuredTool` |
| **LLM Integration** | OpenAI-Compatible HTTPX Client | `httpx` 0.28+ | Configurable OpenAI / local vLLM `/chat/completions` client |
| **Vector Database** | Qdrant | 1.20.2 (Engine) | Persistent vector store with Cosine distance metric |
| **Vector DB Client** | `qdrant-client` | 1.20.0 | Vector index management, upsert, query_points |
| **Testing** | Pytest / HTTPX | 9.2+ / 0.28+ | Unit, regression, and API integration testing |

---

## 5. Project Structure

```text
vietnamese-document-intelligence/
├── app/
│   ├── api/
│   │   ├── security.py               # Optional X-API-Key authentication dependency
│   │   ├── uploads.py                # Shared chunked upload reader (size limit, empty-file check)
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── documents.py          # POST /documents/parse
│   │   │   ├── indexing.py           # POST /documents/index, /search/vector, /search/hybrid, DELETE /documents/{id}
│   │   │   └── rag.py                # POST /rag/query (Milestone 05 Agentic RAG)
│   │   └── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                 # Pydantic Settings & environment variables
│   │   ├── exceptions.py             # Custom domain exceptions & HTTP error mappings
│   │   └── hf_cache.py               # Offline lookup of complete cached Hugging Face model snapshots
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── chunk.py                  # TextChunk, SearchRequest/Response, HybridSearchRequest/Response
│   │   ├── document.py               # DocumentSegment, DocumentParseResponse, HealthResponse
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
│   │   ├── layout_processor.py       # 2-column reading order, bounding boxes, table reconstruction
│   │   ├── llm_service.py            # Configurable OpenAI-compatible / local vLLM HTTPX client (M05)
│   │   ├── ocr_engine.py             # PaddleOCR Vietnamese inference engine
│   │   ├── rag_tools.py              # LangGraph StructuredTool wrapping M04 HybridSearchService (M05)
│   │   ├── reranker_service.py       # BAAI/bge-reranker-v2-m3 FP16 Cross-Encoder & OOM fallback (M04)
│   │   ├── text_chunker.py           # Intelligent structure-aware and table-aware chunker
│   │   └── vector_store.py           # Qdrant client wrapper (upsert, search, deduplication, delete)
│   ├── evaluation/
│   │   ├── __init__.py
│   │   ├── rag_eval.py               # Q&A evaluation set schema, anchor-based evidence matching, deterministic scoring
│   │   └── ragas_metrics.py          # Optional LLM-judged RAGAS metrics (faithfulness, context recall, factual correctness)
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
│   ├── test_indexing_api.py          # /documents/index, /search/vector, delete
│   ├── test_llm_usage.py             # Per-request LLM call and token usage tracking
│   ├── test_ocr_pipeline.py          # OCR detection, layout, 2-column, routing
│   ├── test_rag_eval.py              # RAG evaluation set validation and scoring
│   ├── test_reranker.py              # Cross-Encoder reranking, GPU lock & OOM recovery
│   ├── test_regressions_audit.py     # Regression tests for the code-audit fixes (chunking, layout, delete, config, thread safety)
│   └── test_vector_store.py          # Qdrant collection, upsert, filter, delete
├── .env.example                      # Configuration template
├── .gitignore                        # Git exclusions (caches, virtual environments, large binaries)
├── README.md                         # Project documentation
├── requirements-eval.txt             # Optional evaluation extras (ragas)
└── requirements.txt                  # Python dependencies
```

---

## 6. Installation & Environment Setup

### Prerequisites

- **Python**: 3.11+ (tested on Python 3.13)
- **Git**: Installed and accessible via CLI
- **Docker Desktop**: Required to run the Qdrant vector database container
- **NVIDIA GPU** *(Optional, recommended)*: NVIDIA RTX series with CUDA 12+ drivers (e.g., RTX 3050 6GB Laptop GPU)

### 1. Clone the Repository

```powershell
git clone https://github.com/trungphamss2/vietnamese-document-intelligence.git
cd vietnamese-document-intelligence
```

### 2. Create and Activate Virtual Environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install PyTorch with CUDA 12.4

To enable GPU acceleration on compatible NVIDIA cards:

```powershell
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
```

### 4. Install Dependencies

```powershell
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 7. Configuration (.env)

Copy the sample environment file `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

### Configuration Options

| Variable | Default Value | Description |
| --- | --- | --- |
| `PROJECT_NAME` | `"Vietnamese Document Intelligence & RAG Platform"` | Application title in Swagger UI |
| `VERSION` | `"0.1.0"` | Current API version |
| `ENVIRONMENT` | `"development"` | Runtime mode (`development`, `staging`, `production`) |
| `MAX_FILE_SIZE_BYTES` | `20971520` | Upload file ceiling in bytes (20 MB) |
| `OCR_ENABLED` | `True` | Enable OCR for scanned pages without text layers |
| `OCR_LANG` | `"vi"` | PaddleOCR recognition language |
| `OCR_USE_GPU` | `True` | Allow OCR engine to leverage CUDA if available |
| `OCR_DPI` | `150` | DPI rendering for PDF scanned pages |
| `CHUNK_SIZE` | `512` | Target chunk size in characters |
| `CHUNK_OVERLAP` | `64` | Overlap between adjacent text chunks in characters |
| `MIN_CHUNK_SIZE` | `30` | Discard chunks smaller than this threshold |
| `CHUNK_MAX_TOKENS` | `512` | Maximum token ceiling per chunk |
| `EMBEDDING_MODEL` | `"BAAI/bge-m3"` | Hugging Face model identifier |
| `EMBEDDING_DEVICE` | `"auto"` | Hardware device (`"cuda"`, `"cpu"`, or `"auto"`) |
| `EMBEDDING_BATCH_SIZE` | `4` | Default batch size (optimized for 6GB VRAM) |
| `EMBEDDING_MAX_SEQ_LENGTH` | `512` | Maximum sequence length for BGE-M3 tokenizer |
| `EMBEDDING_DIM` | `1024` | Dense vector dimension produced by BGE-M3 |
| `EMBEDDING_USE_FP16` | `True` | Enable FP16 half-precision on GPU |
| `LOCAL_SNAPSHOT_PATH` | `null` | Optional local path to a pre-downloaded BGE-M3 snapshot (when unset, a complete snapshot in the Hugging Face cache is auto-detected) |
| `QDRANT_HOST` | `"localhost"` | Hostname of the Qdrant service |
| `QDRANT_PORT` | `6333` | REST API port for Qdrant |
| `QDRANT_COLLECTION` | `"vietnamese_documents"` | Target Qdrant collection name |
| `BM25_STORAGE_PATH` | `<project>/data/bm25_index.json` | Persistent JSON path for synchronized BM25 corpus index |
| `BM25_K1` | `1.5` | BM25 term-frequency saturation parameter |
| `BM25_B` | `0.75` | BM25 document-length normalization parameter |
| `RRF_K` | `60` | Reciprocal Rank Fusion rank smoothing constant (used when the request omits `rrf_k`) |
| `RRF_WEIGHT_DENSE` | `1.0` | Weight applied to dense retrieval ranks in RRF |
| `RRF_WEIGHT_SPARSE` | `1.0` | Weight applied to BM25 sparse retrieval ranks in RRF |
| `HYBRID_CANDIDATE_LIMIT` | `20` | Default per-retriever candidate pool before fusion |
| `RERANKER_MODEL` | `"BAAI/bge-reranker-v2-m3"` | Hugging Face Cross-Encoder model identifier |
| `RERANKER_DEVICE` | `"auto"` | Hardware device (`"cuda"`, `"cpu"`, or `"auto"`) |
| `RERANKER_BATCH_SIZE` | `8` | Inference batch size for Cross-Encoder pairs |
| `RERANKER_MAX_LENGTH` | `512` | Maximum tokenized pair sequence length |
| `RERANKER_USE_FP16` | `True` | Enable FP16 half-precision for Cross-Encoder on GPU |
| `RERANKER_SNAPSHOT_PATH` | `null` | Optional local path to pre-downloaded reranker snapshot |
| `LLM_BASE_URL` | `"https://api.openai.com/v1"` | OpenAI-compatible or local vLLM base URL |
| `LLM_API_KEY` | `null` | API key from environment (optional for local vLLM endpoints) |
| `API_KEY` | `null` | When set, clients must send it in the `X-API-Key` header (`/health` stays public) |
| `CORS_ALLOW_ORIGINS` | `["*"]` | Allowed CORS origins (credentials are never allowed) |
| `LLM_MODEL` | `"gpt-4o-mini"` | Target Vietnamese-capable LLM model name |
| `LLM_TEMPERATURE` | `0.0` | Sampling temperature for deterministic grounded generation |
| `LLM_MAX_TOKENS` | `1024` | Maximum completion token limit |
| `LLM_TIMEOUT_SECONDS` | `60.0` | HTTP request timeout per LLM completion call |
| `LLM_MAX_RETRIES` | `2` | Maximum retries on transient HTTP 429/5xx or timeout errors |
| `RAG_MAX_SUB_QUERIES` | `4` | Maximum decomposed sub-queries for multi-hop questions |
| `RAG_MAX_HOP_ITERATIONS` | `2` | Maximum LangGraph retrieval loop iterations |
| `RAG_MAX_TOOL_CALLS` | `6` | Hard cap on hybrid retrieval tool invocations per query |
| `RAG_DEFAULT_TOP_K` | `5` | Default top chunks returned per sub-query tool call |
| `RAG_CANDIDATE_LIMIT` | `20` | Default per-retriever candidate pool in hybrid tool calls |
| `RAG_MAX_EVIDENCE_CHUNKS` | `10` | Maximum deduplicated chunks passed to answer generation |
| `RAG_ENABLE_RERANKING` | `True` | Default Cross-Encoder reranking flag inside RAG retrieval |
| `RAG_ENABLE_CONTEXT_COMPRESSION` | `False` | Send only the evidence sentences/table rows the reranker finds relevant to the LLM |
| `RAG_COMPRESSION_THRESHOLD` | `0.02` | Minimum reranker score (0–1) for a sentence or row to be kept |
| `RAG_COMPRESSION_MIN_KEEP_UNITS` | `2` | Best-scoring units always kept per chunk, whatever their score |
| `RAG_COMPRESSION_MIN_CHUNK_CHARS` | `200` | Chunks shorter than this are sent unchanged |
| `RAG_ENABLE_NUMERIC_GUARDRAIL` | `False` | Check every number in an answer against the cited evidence; regenerate once, then flag |

### LLM Provider Setup (OpenAI or Local vLLM)

Credentials are never hardcoded; configure your `.env` before calling `POST /rag/query`:

- **OpenAI / Hosted OpenAI-Compatible Endpoint**:
  ```ini
  LLM_BASE_URL="https://api.openai.com/v1"
  LLM_API_KEY="sk-your-key-here"
  LLM_MODEL="gpt-4o-mini"
  ```
- **Local vLLM Deployment** (no API key required on `localhost`/`127.0.0.1` unless enforced by your server):
  ```ini
  LLM_BASE_URL="http://127.0.0.1:8001/v1"
  LLM_API_KEY=""
  LLM_MODEL="Qwen/Qwen2.5-7B-Instruct"
  ```
- **OpenRouter free models** (no charge for model ids ending in `:free`):
  ```ini
  LLM_BASE_URL="https://openrouter.ai/api/v1"
  LLM_API_KEY="sk-or-your-key-here"
  LLM_MODEL="nvidia/nemotron-3.5-super-vl:free"
  LLM_MAX_TOKENS=4096
  ```
  Free models are shared and limited: an account that never bought credits gets 50 free requests per day, and individual free models are often rate-limited upstream (HTTP 429), so availability changes over time. Reasoning models such as Nemotron can spend the whole token budget on reasoning and return an empty answer, hence the larger `LLM_MAX_TOKENS`. Prompts sent to free endpoints may be logged by the provider: use them for the synthetic demo data, not for confidential documents.

The LLM client retries HTTP 429 using the provider's `Retry-After` delay, and stops immediately with `LLMRateLimitError` when the provider reports an exhausted daily quota.

### Model Download & Caching

Both `BAAI/bge-m3` (\~2.27 GB) and `BAAI/bge-reranker-v2-m3` are automatically fetched from Hugging Face on initial run and cached in `~/.cache/huggingface/hub`. In offline environments, set `LOCAL_SNAPSHOT_PATH` (for BGE-M3) and `RERANKER_SNAPSHOT_PATH` (for the reranker) to the respective local snapshot directories.

---

## 8. Docker Setup (Qdrant)

The system relies on Qdrant as its persistent vector database. You can start Qdrant using Docker Compose or Docker CLI.

### Option A: Using Docker Compose

Create or use the following `docker-compose.yml` specification in your project root or deployment folder:

```yaml
version: '3.8'

services:
  qdrant:
    image: qdrant/qdrant:v1.20.2
    container_name: qdrant
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - ./qdrant_storage:/qdrant/storage:z
    restart: always
```

Start the container:

```powershell
docker compose up -d
```

### Option B: Using Docker CLI

```powershell
docker run -d `
  -p 6333:6333 `
  -p 6334:6334 `
  -v ${PWD}/qdrant_storage:/qdrant/storage:z `
  --name qdrant `
  qdrant/qdrant:v1.20.2
```

### Persistence Verification

Vector data and payload indices are written directly to `./qdrant_storage`. When the container restarts (`docker restart qdrant`), all indexed points and collection schemas survive intact without data loss.

---

## 9. Running the Application

Ensure Qdrant is running, then start the FastAPI application with Uvicorn:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Access Interactive Documentation

- **Swagger UI**: <http://127.0.0.1:8000/docs>
- **ReDoc**: <http://127.0.0.1:8000/redoc>
- **OpenAPI Schema**: <http://127.0.0.1:8000/openapi.json>

---

## 10. API Documentation

> **Authentication**: when `API_KEY` is set in `.env`, every endpoint below except `GET /health` requires the header `X-API-Key: <your key>` and returns `401` otherwise. With `API_KEY` unset the API is open (development default).

### 1. `GET /health`

Verifies operational health and active environment status.

**Example Request:**

```powershell
curl.exe -X GET "http://127.0.0.1:8000/health"
```

**Example Response (HTTP 200):**

```json
{
  "status": "healthy",
  "version": "0.1.0",
  "environment": "development"
}
```

---

### 2. `POST /documents/parse`

Extracts structured text, layout metadata, and reconstructed tables from an uploaded document without storing it in the vector database.

- **Content-Type**: `multipart/form-data`
- **Parameters**:
  - `file`: Binary file (`.pdf`, `.docx`, `.xlsx`)
  - `enable_ocr` *(Query, boolean, default* `true`*)*: Enable OCR for scanned/raster pages in PDFs

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/documents/parse?enable_ocr=true" `
  -F "file=@data/raw/docx/docx_01_quy_che_noi_bo_doanh_nghiep.docx"
```

**Example Response (HTTP 200):**

```json
{
  "filename": "docx_01_quy_che_noi_bo_doanh_nghiep.docx",
  "file_type": "docx",
  "requires_ocr": false,
  "total_segments": 14,
  "metadata": {
    "file_size_bytes": 38718,
    "page_count": null,
    "sheet_count": null,
    "paragraph_count": 12,
    "table_count": 2,
    "extra": {
      "format": "DOCX"
    }
  },
  "segments": [
    {
      "segment_id": 1,
      "segment_type": "text",
      "page": null,
      "sheet_name": null,
      "text": "QUY CHẾ NỘI BỘ DOANH NGHIỆP VÀ CHÍNH SÁCH ĐÃI NGỘ",
      "table_data": null,
      "source": "native",
      "confidence": null,
      "bbox": null,
      "layout_type": "heading",
      "words": null,
      "metadata": {
        "char_count": 50,
        "style": "Title"
      }
    },
    {
      "segment_id": 2,
      "segment_type": "table",
      "page": null,
      "sheet_name": null,
      "text": "Khung bậc lương kỹ sư AI:\n| Cấp bậc | Mức lương cơ bản | Thưởng dự án |\n| Level 1 | 25,000,000 VND | 10% |\n| Level 2 | 40,000,000 VND | 15% |",
      "table_data": [
        ["Cấp bậc", "Mức lương cơ bản", "Thưởng dự án"],
        ["Level 1", "25,000,000 VND", "10%"],
        ["Level 2", "40,000,000 VND", "15%"]
      ],
      "source": "native",
      "confidence": null,
      "bbox": null,
      "layout_type": "table",
      "words": null,
      "metadata": {
        "row_count": 3,
        "col_count": 3
      }
    }
  ]
}
```

---

### 3. `POST /documents/index`

Parses the document, applies intelligent chunking, computes dense embeddings using BGE-M3 (FP16), upserts vectors into Qdrant, and updates the synchronized BM25 sparse index (`data/bm25_index.json`). Re-indexing the same `document_id` automatically replaces previous entries in both indices.

- **Content-Type**: `multipart/form-data`
- **Form Parameters**:
  - `file`: Binary file (`.pdf`, `.docx`, `.xlsx`)
  - `document_id` *(Optional)*: Custom document identifier. If omitted, it is derived from the filename and a SHA-256 of the file content, so re-uploading identical bytes replaces the same document, while an edited file becomes a new document (pass the old `document_id` explicitly to replace it)
  - `enable_ocr` *(Optional, default* `true`*)*: Enable OCR for scanned pages
  - `chunk_size` *(Optional, `>= 50`)*: Override default chunk character size (HTTP 422 when invalid)
  - `chunk_overlap` *(Optional, `>= 0`)*: Override default overlap (`0` disables overlap)

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/documents/index" `
  -F "file=@data/raw/pdf/pdf_text_01_hop_dong_dich_vu_cntt.pdf" `
  -F "document_id=doc_hop_dong_01"
```

**Example Response (HTTP 201 Created):**

```json
{
  "document_id": "doc_hop_dong_01",
  "filename": "pdf_text_01_hop_dong_dich_vu_cntt.pdf",
  "total_segments": 18,
  "total_chunks": 12,
  "vector_dimension": 1024,
  "processing_time_ms": 1284.50,
  "collection_name": "vietnamese_documents",
  "status": "indexed"
}
```

---

### 4. `POST /search/vector` *(Dense Search Baseline)*

Performs cosine semantic vector search across all indexed chunks in Qdrant.

- **Content-Type**: `application/json`
- **Body Fields**:
  - `query` *(string, required)*: Natural language search string
  - `limit` *(int, default* `5`*)*: Maximum top chunks to return
  - `document_id` *(string, optional)*: Filter search within a specific document
  - `score_threshold` *(float, optional)*: Minimum cosine similarity score threshold

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/search/vector" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "Điều khoản bảo mật thông tin và quyền sở hữu trí tuệ phần mềm",
    "limit": 3
  }'
```

**Example Response (HTTP 200):**

```json
{
  "query": "Điều khoản bảo mật thông tin và quyền sở hữu trí tuệ phần mềm",
  "total_results": 3,
  "search_time_ms": 32.84,
  "results": [
    {
      "chunk_id": "3f6c1a52-8d4e-4b7a-9c21-5e0b7d9a4f13",
      "document_id": "doc_hop_dong_01",
      "filename": "pdf_text_01_hop_dong_dich_vu_cntt.pdf",
      "score": 0.6289,
      "page": 3,
      "content_type": "paragraph",
      "text": "ĐIỀU 6: BẢO MẬT THÔNG TIN VÀ SỞ HỮU TRÍ TUỆ\n6.1 Bên B cam kết bảo mật toàn bộ dữ liệu, mã nguồn và tài liệu kỹ thuật của Bên A. 6.2 Không bên nào được phép cung cấp dữ liệu huấn luyện hoặc kết quả trích xuất cho bất kỳ bên thứ ba nào khi chưa có sự đồng ý bằng văn bản."
    }
  ]
}
```

---

### 5. `POST /search/hybrid`

Executes hybrid retrieval combining BGE-M3 dense vector search and BM25 sparse keyword search via Reciprocal Rank Fusion (RRF), deduplicates candidates by `chunk_id`, and optionally reranks the fused pool using `BAAI/bge-reranker-v2-m3`.

- **Content-Type**: `application/json`
- **Body Fields**:
  - `query` *(string, required)*: Natural language or keyword search query
  - `top_k` *(int, default* `5`*)*: Final number of ranked results to return (`1..100`)
  - `candidate_limit` *(int, default* `20`*)*: Number of candidates retrieved from each branch before fusion (`2..200`)
  - `document_id` *(string, optional)*: Filter candidates to a specific document
  - `enable_reranking` *(bool, default* `true`*)*: Enable `BAAI/bge-reranker-v2-m3` Cross-Encoder reranking
  - `rrf_k` *(int, optional, default* `60`*)*: RRF smoothing constant (`1..200`)
  - `dense_weight` *(float, optional, default* `1.0`*)*: Dense rank weight in RRF
  - `sparse_weight` *(float, optional, default* `1.0`*)*: BM25 sparse rank weight in RRF
  - `score_threshold` *(float, optional)*: Minimum final `score` threshold

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/search/hybrid" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "Mã số thuế và tổng tiền thanh toán hóa đơn VAT",
    "top_k": 5,
    "candidate_limit": 20,
    "document_id": null,
    "enable_reranking": true
  }'
```

**Example Response (HTTP 200):**

```json
{
  "query": "Mã số thuế và tổng tiền thanh toán hóa đơn VAT",
  "total_results": 5,
  "dense_candidates_count": 20,
  "sparse_candidates_count": 20,
  "fused_candidates_count": 31,
  "rerank_applied": true,
  "search_time_ms": 313.80,
  "results": [
    {
      "chunk_id": "a91d27c4-60b3-4e58-8f0a-2c7e41d5b869",
      "document_id": "doc_hoa_don_vat",
      "filename": "pdf_scan_01_hoa_don_vat.pdf",
      "page": 1,
      "content_type": "paragraph",
      "text": "HÓA ĐƠN GIÁ TRỊ GIA TĂNG ... Mã số thuế: 0312345678 ...",
      "score": 0.9412,
      "rrf_score": 0.0325,
      "dense_rank": 2,
      "dense_score": 0.6541,
      "sparse_rank": 1,
      "sparse_score": 14.8205,
      "rerank_score": 0.9412,
      "metadata": {
        "chunk_index": 1
      }
    }
  ]
}
```

**Response Schema Notes**: Each `HybridSearchResultItem` exposes `rrf_score`, `rerank_score` (`null` when `enable_reranking=false`), `dense_rank`, `dense_score`, `sparse_rank`, and `sparse_score`, while `score` reflects the final ranking score (`rerank_score` if reranked, otherwise `rrf_score`).

---

### 6. `POST /rag/query`

Executes the Milestone 05 LangGraph Agentic RAG pipeline: routes simple vs multi-hop queries, invokes M04 Hybrid Search across sub-queries, deduplicates evidence chunks, generates a strictly grounded Vietnamese answer using the configured OpenAI-compatible or local vLLM model, and validates source citations.

- **Content-Type**: `application/json`
- **Body Fields**:
  - `query` *(string, required)*: User question in Vietnamese or English
  - `top_k` *(int, default* `5`*)*: Maximum chunks retrieved per sub-query (`1..20`)
  - `candidate_limit` *(int, default* `20`*)*: Per-retriever candidates before fusion (`2..100`)
  - `document_id` *(string, optional)*: Restrict retrieval to a single `document_id`
  - `enable_reranking` *(bool, default* `true`*)*: Enable `BAAI/bge-reranker-v2-m3` during tool retrieval
  - `max_iterations` *(int, optional)*: Override maximum multi-hop retrieval iterations (`1..5`)

**Example Request:**

```powershell
curl.exe -X POST "http://127.0.0.1:8000/rag/query" `
  -H "Content-Type: application/json" `
  -d '{
    "query": "Đối chiếu mức lương Level 2 trong quy chế nội bộ và ngân sách nâng cấp GPU trong đề xuất dự án RAG?",
    "top_k": 5,
    "candidate_limit": 20,
    "enable_reranking": true
  }'
```

**Example Response (HTTP 200):**

```json
{
  "query": "Đối chiếu mức lương Level 2 trong quy chế nội bộ và ngân sách nâng cấp GPU trong đề xuất dự án RAG?",
  "answer": "Theo Quy chế nội bộ, mức lương cơ bản cho Level 2 là 40,000,000 VND với thưởng dự án 15%. Trong Đề xuất dự án RAG, ngân sách nâng cấp máy chủ GPU được đề xuất là 120,000,000 VND.",
  "citations": [
    {
      "chunk_id": "7be04f3d-1a95-42c6-b3d8-90f6e5a2c471",
      "document_id": "doc_quy_che",
      "filename": "docx_01_quy_che_noi_bo_doanh_nghiep.docx",
      "page": null,
      "content_type": "table",
      "score": 0.9412,
      "excerpt": "| Level 2 | 40,000,000 VND | 15% |"
    },
    {
      "chunk_id": "c2850e7a-4f1d-4936-a6b0-3d98f17e0b25",
      "document_id": "doc_de_xuat_rag",
      "filename": "docx_02_de_xuat_du_an_rag.docx",
      "page": null,
      "content_type": "table",
      "score": 0.8920,
      "excerpt": "Ngân sách đề xuất nâng cấp máy chủ GPU: 120,000,000 VND."
    }
  ],
  "insufficient_evidence": false,
  "status": "answered",
  "metadata": {
    "route": "multi_hop",
    "sub_queries": [
      "Mức lương Level 2 trong quy chế nội bộ doanh nghiệp",
      "Ngân sách nâng cấp GPU trong đề xuất dự án RAG"
    ],
    "iterations": 1,
    "tool_calls": 2,
    "total_retrieved_chunks": 6,
    "unique_evidence_chunks": 4,
    "model": "gpt-4o-mini",
    "insufficient_evidence": false,
    "validation_passed": true,
    "execution_time_ms": 1420.55,
    "llm_calls": 2,
    "prompt_tokens": 2310,
    "completion_tokens": 185,
    "total_tokens": 2495,
    "evidence_chars": 3120,
    "compressed_evidence_chars": null,
    "unsupported_numbers": null
  }
}
```

`llm_calls` counts the chat completions made for the query (router + generation, plus retries and follow-up hops). The token fields are the provider-reported `usage` totals and are `null` when the provider does not report usage. `evidence_chars` is the size of the retrieved evidence text; `compressed_evidence_chars` is what was actually sent to the LLM when contextual compression is enabled (`null` when it is off). `unsupported_numbers` lists numbers of the answer that the numeric guardrail could not find in the cited evidence (`[]` when all were found, `null` when the guardrail is off or the query was refused); a non-empty list also sets `validation_passed` to `false`.

**Error Responses**: Returns `400` for blank queries, `422` for empty/invalid JSON payloads, `502` on upstream LLM provider errors, and `504` on LLM timeouts. Private chain-of-thought is never exposed.

---

### 7. `DELETE /documents/{document_id}`

Deletes all points and indexed payloads associated with the given `document_id` from both Qdrant and the synchronized BM25 index.

**Example Request:**

```powershell
curl.exe -X DELETE "http://127.0.0.1:8000/documents/doc_hop_dong_01"
```

**Example Response (HTTP 200):**

```json
{
  "document_id": "doc_hop_dong_01",
  "status": "deleted",
  "deleted_points": 12
}
```

---

## 11. Demo Dataset & Ground Truth

> [!NOTE] 💡
> Synthetic Dataset Disclosure: All 10 documents in data/raw/ are synthetic business documents created specifically for testing and benchmark reproducibility. They contain no confidential, proprietary, or personal enterprise data.

| ID | File Path | Format | Pages/Sheets | Structure & Key Characteristics | Ground Truth |
| --- | --- | --- | --- | --- | --- |
| **DOC-01** | `data/raw/pdf/pdf_text_01_hop_dong_dich_vu_cntt.pdf` | PDF | 3 Pages | Native text layer, synthetic IT contract, 7 legal clauses, signature blocks | None |
| **DOC-02** | `data/raw/pdf/pdf_text_02_bao_cao_tai_chinh_quy.pdf` | PDF | 3 Pages | Native text layer, synthetic quarterly report, 10x4 bordered data table | None |
| **DOC-03** | `data/raw/pdf/pdf_scan_01_hoa_don_vat.pdf` | PDF | 1 Page | 100% scanned raster image (150 DPI), synthetic VAT invoice, itemized table | `pdf_scan_01_hoa_don_vat.txt` |
| **DOC-04** | `data/raw/pdf/pdf_scan_02_bien_ban_nghiem_thu.pdf` | PDF | 1 Page | 100% scanned raster image (150 DPI), synthetic handover record, red seal | `pdf_scan_02_bien_ban_nghiem_thu.txt` |
| **DOC-05** | `data/raw/docx/docx_01_quy_che_noi_bo_doanh_nghiep.docx` | DOCX | \- | 3 heading levels, hybrid policy paragraphs, 2 salary/reward tables | None |
| **DOC-06** | `data/raw/docx/docx_02_de_xuat_du_an_rag.docx` | DOCX | \- | Synthetic proposal, 5-milestone roadmap table, GPU budget table | None |
| **DOC-07** | `data/raw/xlsx/xlsx_01_ke_hoach_ngan_sach_2026.xlsx` | XLSX | 3 Sheets | Financial budget workbook (`TongQuanNganSach`, `ChiTietChiPhiQuy1`), dates, nulls | None |
| **DOC-08** | `data/raw/xlsx/xlsx_02_quan_ly_nhan_su_va_du_an.xlsx` | XLSX | 3 Sheets | Synthetic HR workbook (`DanhSachNhanSu`, `PhanCongDuAn`), dates, nulls | None |
| **DOC-09** | `data/raw/pdf/pdf_complex_01_bang_gia_dich_vu_cloud.pdf` | PDF | 2 Pages | Multi-tier catalog (Starter, Pro, Enterprise), add-on service table | None |
| **DOC-10** | `data/raw/pdf/pdf_complex_02_ban_tin_cong_nghe_hai_cot.pdf` | PDF | 2 Pages | 2-column parallel layout separated by vertical rule, banner header, summary table | None |

To validate dataset integrity and format constraints:

```powershell
python scripts/validate_demo_dataset.py
```

---

## 12. Evaluation & Benchmark Results

> **Note**: the OCR (section 1), semantic search (section 3) and hybrid retrieval (section 4) figures were re-measured on 2026-12-03 with the current code (after the code-audit fixes) against Docker Qdrant on an RTX 3050 6GB Laptop GPU. The VRAM/latency grid (section 2) was not re-run and still reflects the Milestone 03 measurements.

### 1. Vietnamese OCR Benchmark (Milestone 02)

Evaluated against synthetic scanned documents with character-level and word-level ground truth using Levenshtein distance:

| Metric | Result | Target / Standard | Interpretation |
| --- | --- | --- | --- |
| **OCR Pipeline Success Rate** | **100.0%** (2/2 scanned PDFs) | 100.0% | Pipeline stability (all pages routed & processed without crashing) |
| **Average Confidence Score** | **0.9804** |  | Model certainty across detected text lines |
| **Character Error Rate (CER)** | **65.83%** |  | Objective character-level error against the ground-truth text, which also penalises reading-order differences (analyzed below) |
| **Word Error Rate (WER)** | **94.24%** |  | Word-level error against the ground-truth text (analyzed below) |
| **Average Latency per Page** | **60.39s** (CPU inference) | Informational | CPU execution time on Windows Python 3.13 |

> [!IMPORTANT] 📌
> Interpretation of Pipeline Success vs. Recognition Accuracy: The 100% pipeline success rate indicates that all scanned pages were processed without runtime failures, not perfect recognition accuracy. Per document the re-run (2026-12-03) gives CER 76.6% / WER 107.6% for `pdf_scan_01_hoa_don_vat.pdf` and CER 54.4% / WER 84.4% for `pdf_scan_02_bien_ban_nghiem_thu.pdf` (lower-cased, whitespace-normalised). The character count of the OCR output is close to the ground truth (1,263 vs 1,281 and 1,682 vs 1,821), so most of the error is **reading order and table flattening**, not missed text: the layout heuristics emit header, table and footer blocks in a different order from the ground-truth text, and tables are rendered as Markdown rows. The earlier figure of CER 17.47% / WER 57.79% (2026-11-20) predates the later layout changes; the unmodified Milestone 05 code reproduces the lower accuracy on the same files (CER 74.95% / WER 102.34%), and the code-audit reading-order fix improves the second document (CER 68.6% to 54.4%). Improving reading order on invoice-style pages is open work (see Known Limitations).

*Reference:* `data/evaluation_report.json`

---

### 2. RTX 3050 6GB VRAM & Latency Benchmark (Milestone 03)

Benchmarked on **NVIDIA GeForce RTX 3050 6GB Laptop GPU** (CUDA 12.4, Driver 577.05) using **BAAI/bge-m3** with FP16 half-precision:

| Batch Size | Sequence Length | Latency (ms) | Throughput (smp/s) | Active Tensor VRAM | Peak Reserved VRAM | Available Headroom | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 256 | 39.5 | 25.3 | 1,091.2 MB | 2,102.0 MB | 4,041.5 MB | **PASS** |
| 2 | 256 | 46.2 | 43.3 | 1,091.2 MB | 2,104.0 MB | 4,039.5 MB | **PASS** |
| 4 | 256 | 70.3 | 56.9 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 8 | 256 | 119.2 | 67.1 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 1 | 512 | 53.4 | 18.7 | 1,091.2 MB | 2,104.0 MB | 4,039.5 MB | **PASS** |
| 2 | 512 | 74.3 | 26.9 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| **4** *(Recommended)* | **512** | **125.7** | **31.8** | **1,091.2 MB** | **2,100.0 MB** | **4,043.5 MB** | **PASS** |
| 8 | 512 | 225.2 | 35.5 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 1 | 1024 | 76.7 | 13.0 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 2 | 1024 | 132.9 | 15.1 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 4 | 1024 | 246.0 | 16.3 | 1,091.2 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |
| 8 | 1024 | 476.5 | 16.8 | 1,267.3 MB | 2,100.0 MB | 4,043.5 MB | **PASS** |

#### Numerical Consistency Check (FP16 CUDA vs FP32 CPU):

- **Average Cosine Similarity**: `0.999999` (Target $\ge 0.999$)
- **Minimum Cosine Similarity**: `0.999999`
- **Max Absolute Difference**: `0.000315`
- **OOM Events**: **0** (100% stability across all 12 grid points)
- **VRAM Headroom**: Maintained $\ge 4.0\text{ GB}$ headroom on a 6GB GPU.

*Reference:* `data/vram_benchmark_report.json`

---

### 3. Semantic Search Retrieval Benchmark (Milestone 03)

Evaluated across the 10 pre-indexed synthetic demo documents (101 chunks in Qdrant) using domain-specific Vietnamese queries. The 16-query benchmark execution (re-run on 2026-12-03 after the code-audit fixes) recorded in `data/semantic_search_report.json` yielded the following metrics:

| Retrieval Metric | Verified Result (16 Queries) | Target Threshold | Status |
| --- | --- | --- | --- |
| **Top-1 Retrieval Accuracy** | **68.75%** (11/16 queries) |  | Analyzed below |
| **Top-3 Retrieval Accuracy** | **93.75%** (15/16 queries) |  | Analyzed below |
| **Average Top-1 Similarity Score** | **0.6172** |  | **PASS** |
| **Average Search Latency** | **42.63 ms** |  | **PASS** |

*Analysis of Retrieval Gaps*: Pure dense cosine similarity cross-retrieves semantically related documents. Top-1 misses are `Q04` (financial-risk query answered by the AI proposal DOCX), `Q07` (handover minutes query answered by the budget XLSX, the only Top-3 miss), `Q12`, `Q13`, and `Q16`. This confirms the necessity of **Milestone 04 (Hybrid Search with BM25 and Cross-Encoder Reranking)**, which reaches 93.75% Top-1 on the same 16 queries (see below).

The benchmark runner in `scripts/evaluate_search.py` covers all 10 synthetic documents (DOC-01 to DOC-10) with 16 queries. Results are reported strictly from verified runs on disk without extrapolation.

*Reference:* `data/semantic_search_report.md`

---

### 4. Hybrid Retrieval & Reranking Benchmark (Milestone 04)

Evaluated using the 16 Vietnamese benchmark queries over the 10 synthetic documents (101 chunks), with `K=5`, `candidate_limit=20`, and `rrf_k=60`:

| Method | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Top-1 Accuracy | Top-3 Accuracy | Avg Latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 48.44% | 31.25% | 0.6719 | 0.5145 | 68.75% | 75.00% | 0.4 ms |
| Dense | 58.59% | 41.25% | 0.6979 | 0.5883 | 68.75% | 93.75% | 49.8 ms |
| Hybrid RRF | 56.77% | 37.50% | 0.7969 | 0.6024 | 75.00% | 87.50% | 50.0 ms |
| Hybrid + Reranker | 58.85% | 41.25% | 0.8750 | 0.6476 | 93.75% | 93.75% | 295.0 ms |

#### Latency Percentiles & Combined GPU Footprint

- **Latency (p50 / p95)**: BM25 (`0.3 ms` / `0.6 ms`), Dense (`45.6 ms` / `68.4 ms`), Hybrid RRF (`51.1 ms` / `60.2 ms`), Hybrid + Reranker (`280.9 ms` / `363.0 ms`).
- **Measured Retrieval Gain**: Adding Cross-Encoder reranking on top of Hybrid RRF improved **Top-1 accuracy from 68.75% (Dense) to 93.75% (Hybrid + Reranker)** and **MRR@5 from 0.6979 to 0.8750**, resolving exact-identifier and financial-figure ambiguities across documents.
- **Combined RTX 3050 6GB VRAM Footprint** (`BAAI/bge-m3` FP16 + `BAAI/bge-reranker-v2-m3` FP16 co-resident): `2,174.2 MB` active allocated (`2,219.3 MB` peak allocated), `3,168.0 MB` reserved (`4,152.0 MB` peak reserved) out of `6,143.5 MB` total VRAM, serialized via `_GPU_INFERENCE_LOCK`.
- **Remaining OCR-Induced Failure (`Q08`)**: BM25, Hybrid RRF, and Hybrid + Reranker all miss `pdf_scan_02_bien_ban_nghiem_thu.pdf` at Top-1 for `Q08` (only Dense gets it), because upstream scanned-page OCR errors distort key query terms (e.g., `"Tiêu chun k thut"` instead of `"tiêu chuẩn kỹ thuật"`).

> [!NOTE] 📌
> Benchmark Environment Disclosure: the M04 four-way evaluation was re-run on 2026-12-03 against the Docker Qdrant container (`docker_localhost_6333`, collection `vietnamese_documents_m04_eval`), so latencies include local network transport. The earlier run used `embedded_in_memory` Qdrant. Ground truth is now defined by text anchors inside each expected document instead of chunk indices (verified to select the same 58 relevant chunks), so chunking changes no longer silently invalidate it; the benchmark also builds its BM25 index in a temporary file instead of overwriting the application's `data/bm25_index.json`.

*References:* `data/hybrid_retrieval_report.md`, `data/hybrid_retrieval_report.json`

### 5. Agentic RAG End-to-End Evaluation (Milestone 06 baseline)

`data/ground_truth/rag_eval_dataset.json` holds 47 Vietnamese questions over the 10 demo documents, each with a reference answer, the facts a correct answer must contain, and its evidence located by **text anchors** (not chunk indices, so chunker changes do not invalidate it):

| Group | Questions | Purpose |
| --- | ---: | --- |
| `simple` / native documents | 25 | Single-fact lookups in PDF text, DOCX and XLSX |
| `simple` / scanned documents | 6 | Lookups that depend on OCR output |
| `multi_hop` | 9 | Cross-document reasoning (2 of them mix scanned and native sources) |
| `unanswerable` | 7 | The answer is absent; the correct behaviour is `insufficient_evidence` |

The set is a draft written from the demo documents and should be reviewed before results are reported as authoritative.

`scripts/evaluate_rag.py` runs every question through the full LangGraph pipeline and reports:

- **Deterministic metrics** (no judge LLM): correct behaviour (answer vs. refuse), false refusal rate, unsupported answer rate, fact recall, evidence retrieved, evidence cited, citation precision, latency, LLM calls and tokens, all broken down by question and source type.
- **RAGAS metrics** with `--ragas` (judge LLM, `pip install -r requirements-eval.txt`): faithfulness, context recall, factual correctness. RAGAS telemetry is disabled by the script.

```powershell
python scripts/index_demo_dataset.py               # index the demo documents into Qdrant + BM25
python scripts/evaluate_rag.py --ids S01,M01,U01   # smoke test (a few LLM calls)
python scripts/evaluate_rag.py --ragas             # full baseline -> data/rag_eval_report_baseline.{json,md}
python scripts/evaluate_rag.py --resume            # continue after a daily quota stopped the run
```

The script waits `--delay` seconds (default 3) between questions, prints the remaining OpenRouter free quota before starting, stops cleanly when the provider quota is exhausted (saving the finished questions), and `--resume` re-runs only the missing or failed questions with the same model.

**Status (2026-12-04)**: the baseline is **partially measured**: 21 of 47 questions (S01–S21, all `simple` questions over native documents) with `nvidia/nemotron-3.5-super-vl:free` on OpenRouter, without RAGAS, before the free daily quota (50 requests) ran out. On those 21 questions behaviour, fact recall, evidence retrieved and evidence cited were all 100% and citation precision 90.5% (4 answers cited one extra chunk); mean latency about 10 s and about 2,950 tokens per question. These are the easiest questions in the set, so the numbers do **not** describe the whole pipeline: scanned, multi-hop and unanswerable questions are still pending (`--resume`). Each question costs at least 2 LLM calls (more for multi-hop), and `--ragas` adds several judge calls per answered question.

### 6. Contextual Compression (Milestone 06)

With `RAG_ENABLE_CONTEXT_COMPRESSION=True`, each evidence chunk is split into units (sentences for prose, rows for tables) and the existing `bge-reranker-v2-m3` scores every unit against the question and the sub-queries that retrieved the chunk. Units scoring at least `RAG_COMPRESSION_THRESHOLD`, plus the `RAG_COMPRESSION_MIN_KEEP_UNITS` best units, are sent to the LLM; table titles and header rows are always kept, and removed sentences are marked with `…`. Only the generation prompt is compressed: citations, excerpts and the evidence returned for evaluation keep the original chunk text. If scoring fails, the chunk is sent uncompressed. It is **off by default** so the Milestone 05 baseline stays comparable.

Single line breaks are not treated as sentence boundaries, because PDF text breaks lines inside sentences and between a table label and its values (e.g. `7. Lợi nhuận sau thuế (NPAT)` / `5.680` / `10.664`); such chunks are therefore compressed little or not at all.

Offline calibration (2026-12-04, no LLM): top-5 hybrid results for the 40 answerable questions of the evaluation set, scored against the question only, checking whether each evidence anchor survives compression:

| Threshold | Min. kept units | Evidence anchors kept | Evidence text sent |
| ---: | ---: | ---: | ---: |
| 0.01 | 1 | 44 / 44 | 71.3% |
| **0.02** | **2** | **44 / 44** | **87.3%** |
| 0.02 | 1 | 42 / 44 (M07, M08 lost) | 70.3% |
| 0.10 | 2 | 44 / 44 | 86.8% |

The default (0.02 / 2) keeps every evidence anchor and removes about 13% of the evidence text. Keeping only one unit per chunk saves about 30%, and at threshold 0.01 it still kept every anchor here, but the margin is thin: at 0.02 it already dropped the evidence of two multi-hop questions, so the default stays conservative. The effect on answer quality and tokens has **not been measured with an LLM yet**: run `python scripts/evaluate_rag.py --tag compression` with compression enabled and compare it with the baseline report (`--resume` refuses to mix runs with different compression settings).

### 7. Numeric Grounding Guardrail (Milestone 06)

With `RAG_ENABLE_NUMERIC_GUARDRAIL=True`, every number in a generated answer (amounts, percentages, dates, counts, codes) must appear in the chunks the answer cites, or in the question. The check is deterministic and makes no extra LLM call. If a number is missing, the answer is regenerated once with feedback naming the number; if it is still missing, the answer is returned with `unsupported_numbers` set and `validation_passed=false` rather than being hidden or turned into a refusal, because the check itself can be wrong.

A number matches when one of its readings matches the evidence: Vietnamese and English separators (`1.200.000.000` and `1,2 tỷ`), unit words (`58.200 triệu` against a table in millions), and dates written differently (`28/04/2026`, `28 tháng 4 năm 2026`). Sums and differences of two evidence numbers are accepted for comparison answers (`cao hơn 50.000.000`, `tăng 15.7 điểm`), but only between decimals or numbers of at least 1000; small integers must appear literally.

Offline check (2026-12-04, no LLM, `data/rag_eval_report_baseline.json`):

| Check | Result |
| --- | --- |
| Correct baseline answers (S01–S21) flagged | 0 / 21 |
| Reference answers of all 40 answerable questions flagged | 1 / 40 (S13 mentions "quý 2" from a chunk the reference does not cite) |
| Baseline answers with one number deliberately changed, caught | 20 / 21 |

**Limitation**: matching is by value, not by position, so a wrong small number is missed when the same value appears elsewhere in the cited chunks (the missed case changed `02 ngày` to `03 ngày` in a chunk that also contains a 3). Numbers written only in words are not checked. Like compression, the guardrail is off by default and its effect on real LLM answers has not been measured yet.

---

## 13. Testing

The repository maintains automated test suites across parser units, OCR vision processing, chunking logic, embedding resilience, and API integration.

### Run Full Test Suite

```powershell
pytest -v
```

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
```

> [!NOTE]
> `tests/test_vector_store.py` and the live-Qdrant tests in `tests/test_indexing_api.py` require a running Qdrant instance on `localhost:6333`. The M05 tests in `tests/test_agentic_rag.py` use deterministic mocked LLM and hybrid-search components so they run offline without external LLM API keys. Full regression suite verification (`pytest -v`): **215 passed** across all 17 test modules with Qdrant running on `localhost:6333`.

---

## 14. Known Limitations

1. **CPU OCR Inference Latency**: Due to PaddlePaddle wheel availability on Windows with Python 3.13, OCR currently runs in CPU inference mode, requiring \~60.4s per page for full-resolution scanned PDFs. GPU acceleration for PaddlePaddle is currently supported on Linux with compatible CUDA releases; performance on dedicated GPU configurations remains to be benchmarked in production environments.
2. **Complex Merged Tables**: Single-level tabular grids are mapped to row/column arrays. Multi-level headers and merged cells (`rowspan`/`colspan`) in scanned image documents undergo simplified linear reconstruction.
3. **Upstream OCR Noise Impact on Retrieval**: Character-level recognition errors on scanned documents (such as degraded Vietnamese diacritics in `pdf_scan_02_bien_ban_nghiem_thu.pdf`) reduce both lexical BM25 matching and Cross-Encoder precision, as observed on `Q08` in the M04 benchmark.
4. **Reranker Latency & Evaluation Scope**: Cross-Encoder reranking adds \~245 ms per query over RRF-only search (`295.0 ms` vs `50.0 ms` avg on RTX 3050 6GB; set `enable_reranking: false` when lower latency is preferred). Benchmark results reflect 16 queries over 10 synthetic documents (Docker Qdrant) and should be re-validated on target production corpora.
5. **Native-PDF tables are not reconstructed**: only the OCR path rebuilds tables and 2-column reading order. Digital PDF pages are extracted as one text block per page, so tables inside native PDFs reach the chunker as flowing text and do not get table-aware chunking (DOCX and XLSX tables do).
6. **Layout heuristics**: heading, table and 2-column detection for OCR pages is geometric/regex based (e.g. a 2-cell row is a table only when one cell is short), and was validated on synthetic lines and 2 scanned documents, not on a broad corpus.
7. **Authentication is opt-in**: set `API_KEY` to require an `X-API-Key` header on every route except `/health`; when it is unset the API is open (a warning is logged at startup) and `CORS_ALLOW_ORIGINS` defaults to `["*"]`. Set both before exposing the service, since `/rag/query` spends the configured LLM key and `DELETE /documents/{id}` removes data.
8. **External LLM Dependency & Pending End-to-End RAG Baseline**: `POST /rag/query` requires an active OpenAI-compatible API key (`LLM_API_KEY`) or local vLLM server (`LLM_BASE_URL`). Milestone 05 correctness is verified via deterministic mocked LangGraph and API tests. The end-to-end evaluation set and harness (`scripts/evaluate_rag.py`, RAGAS optional) exist, but the baseline has only been run for 21 of the 47 questions so far (free-tier daily LLM quota).
9. **OCR Reading Order on Invoice-Style Scans**: the layout heuristics can place a page's blocks in a different order from the visual reading order (for example the header/seller block after the line-item table in `pdf_scan_01_hoa_don_vat.pdf`). This inflates CER/WER against ground truth (65.83% / 94.24% overall on the demo scans) and splits related content across chunks, although retrieval benchmarks still reach 93.75% Top-1 with reranking.

---

## 15. Roadmap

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
  - [ ] Baseline measurement of the Milestone 05 pipeline against a real LLM (21/47 questions done)
  - [x] Sentence-level contextual compression for retrieved chunks (off by default; LLM evaluation pending)
  - [x] Numeric grounding guardrail: numbers in answers must be backed by cited evidence (off by default; LLM evaluation pending)
  - [ ] Further hallucination guardrails (claim-level factuality checking)
  - [ ] Automated RAG evaluation pipeline using RAGAS (TruLens deferred unless needed)

- [ ] **Milestone 07: Scalable Asynchronous Queue & Distributed Processing**

  - Background asynchronous task workers via Celery and Redis
  - Document ingestion job status tracking and webhook notifications
  - Batch document processing queue for large enterprise backlogs

- [ ] **Milestone 08: Production Observability, Tracing & Containerized Deployment**

  - Full Docker containerization with multi-stage production builds
  - OpenTelemetry distributed tracing and Prometheus/Grafana metrics
  - Automated CI/CD pipeline with GitHub Actions and security scanning