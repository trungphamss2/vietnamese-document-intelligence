# Vietnamese Document Intelligence & RAG Platform

![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white) ![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-3776AB?logo=python&logoColor=white) ![Qdrant](https://img.shields.io/badge/Qdrant-1.20.2-DC382D?logo=qdrant&logoColor=white) ![BGE-M3](https://img.shields.io/badge/Embedding-BAAI%2Fbge--m3-blue) ![PaddleOCR](https://img.shields.io/badge/OCR-PaddleOCR%20PP--OCRv6-orange) ![PyTorch](https://img.shields.io/badge/PyTorch-2.6.0%2Bcu124-EE4C2C?logo=pytorch&logoColor=white)

Question answering with citations over Vietnamese business documents: PDF (digital and scanned), DOCX and XLSX. The platform parses and OCRs the documents, restores reading order and tables, indexes them for hybrid search (BGE-M3 dense vectors + BM25, fused with RRF and reranked by a cross-encoder), and answers questions with a LangGraph agent that splits multi-hop questions, cites its sources and refuses when the documents do not contain the answer. It runs on a single laptop GPU (RTX 3050 6 GB) and ships with a web UI.

Vietnamese business and technical documents present distinct engineering challenges: diacritical marks, tone placement (UTF-8 NFC), complex multi-column layouts, mixed digital/scanned pages in a single PDF, multi-sheet financial workbooks, and embedded tabular structures.

## Results

Measured on 10 synthetic Vietnamese documents (contracts, invoices, minutes, reports, spreadsheets; 2 of them scanned). Every figure comes from a dated run; details and methodology are in [docs/BENCHMARKS.md](docs/BENCHMARKS.md) and [docs/RAG_EVALUATION.md](docs/RAG_EVALUATION.md).

| What | Result | Measured |
| --- | --- | --- |
| **Agentic RAG**, 47 questions (31 simple, 9 multi-hop, 7 unanswerable) | **97.9%** correct behaviour; 100% on simple questions, 88.9% on multi-hop, all 7 unanswerable questions refused | 2026-12-04 to 06, free OpenRouter model, index before the OCR fix |
| **Hybrid retrieval + reranker**, 16 queries | **93.75%** Top-1 document, MRR@5 0.875, Recall@5 60.94% | 2026-12-06 |
| **Vietnamese OCR**, 2 scanned pages | CER **17.47%**, WER 57.79% | 2026-12-06 |
| **Latency** | ~245 ms per hybrid search with reranking; 13.2 s per RAG answer on average (free hosted LLM) | search 2026-12-06; RAG 2026-12-04 to 06 |

The evaluation set is a draft written for the demo documents and has not been independently reviewed.

## Web UI

Start the API and open <http://127.0.0.1:8000/>: a chat-style page asks questions and shows each answer with its sources (file, page, excerpt) and processing details; a documents page uploads files with live indexing progress, lists and deletes documents. Light and dark themes, works on phones. The page can be shared publicly for free through a Cloudflare Tunnel while this machine is running; see [docs/SETUP.md](docs/SETUP.md).

## How It Works

1. **Ingest and validate** `.pdf`, `.docx`, `.xlsx` uploads (20 MB limit, integrity checks).
2. **Route each PDF page**: pages with a text layer are read with PyMuPDF; scanned pages go to PaddleOCR PP-OCRv6 (Vietnamese).
3. **Restore layout**: reading order (including two-column pages), headings, paragraphs and tables from OCR boxes.
4. **Chunk** by structure, keeping table headers with every table chunk.
5. **Embed** with BAAI/bge-m3 (1024-dim, FP16 on CUDA, OOM fallback to smaller batches and CPU).
6. **Index** the same chunks into Qdrant and a BM25 index, kept in sync on indexing and deletion.
7. **Retrieve** with dense + BM25 search fused by Reciprocal Rank Fusion, reranked by BAAI/bge-reranker-v2-m3.
8. **Answer** with a LangGraph agent: classify the question (simple / multi-hop), search per sub-question, aggregate evidence, generate a grounded answer with verified citations, or return `insufficient_evidence`.

## Key Features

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

## Architecture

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


## Technology Stack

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

## Quick Start

Requires Python 3.11+ (tested on 3.13), Docker Desktop and, optionally, an NVIDIA GPU with CUDA 12. Commands are for Git Bash; [docs/SETUP.md](docs/SETUP.md) has the PowerShell and Linux variants.

```bash
git clone https://github.com/trungphamss2/vietnamese-document-intelligence.git
cd vietnamese-document-intelligence
python -m venv .venv
.venv/Scripts/pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
.venv/Scripts/pip install -r requirements.txt
cp .env.example .env            # then set LLM_BASE_URL / LLM_API_KEY / LLM_MODEL, and API_KEY before exposing it

docker run -d -p 6333:6333 -p 6334:6334 -v "$PWD/qdrant_storage:/qdrant/storage" --name qdrant qdrant/qdrant:v1.20.2
.venv/Scripts/python.exe scripts/index_demo_dataset.py     # index the 10 demo documents
.venv/Scripts/uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Then open <http://127.0.0.1:8000/> for the web UI or <http://127.0.0.1:8000/docs> for the interactive API.

## Documentation

| Document | Contents |
| --- | --- |
| [docs/SETUP.md](docs/SETUP.md) | Installation, Qdrant with Docker, running the API, web UI, public access via Cloudflare Tunnel |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Every `.env` setting, LLM providers (OpenAI, vLLM, OpenRouter free models), model caching |
| [docs/API.md](docs/API.md) | REST endpoints with request and response examples |
| [docs/BENCHMARKS.md](docs/BENCHMARKS.md) | Demo dataset, OCR, GPU memory, semantic and hybrid retrieval benchmarks |
| [docs/RAG_EVALUATION.md](docs/RAG_EVALUATION.md) | 47-question RAG evaluation, contextual compression, numeric guardrail, multi-hop fixes |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Project structure and test suite |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Milestones in detail |

## Project Status

| Milestone | Objective | Status |
| --- | --- | --- |
| **M01** | Multi-format document parsing pipeline & REST API | Completed |
| **M02** | Vietnamese OCR, per-page routing & layout processing | Completed |
| **M03** | Intelligent chunking, BGE-M3 FP16 embedding & Qdrant | Completed |
| **M04** | Hybrid retrieval (dense + BM25) & cross-encoder reranking | Completed |
| **M05** | Agentic RAG with LangGraph & multi-hop reasoning | Completed |
| **M06** | Contextual compression, guardrails & evaluation (compression and guardrails off by default, not measured with a real LLM) | Completed |
| **M07** | Asynchronous indexing queue (in-process worker, jobs persisted in SQLite, batch upload; external queue is future work) | Completed |
| **M08** | Observability & containerized deployment (Docker Compose CPU stack, Prometheus `/metrics`, GitHub Actions CI; tracing is future work) | Completed |
| **M09** | Web UI & free public access (models preloaded at start; named tunnel documented) | Completed |

## Known Limitations

1. **CPU OCR Inference Latency**: Due to PaddlePaddle wheel availability on Windows with Python 3.13, OCR currently runs in CPU inference mode, requiring \~60 s per page for full-resolution scanned PDFs (one run on 2026-12-06 took \~278 s per page, cause not investigated). GPU acceleration for PaddlePaddle is currently supported on Linux with compatible CUDA releases; performance on dedicated GPU configurations remains to be benchmarked in production environments.
2. **Complex Merged Tables**: Single-level tabular grids are mapped to row/column arrays. Multi-level headers and merged cells (`rowspan`/`colspan`) in scanned image documents undergo simplified linear reconstruction.
3. **Upstream OCR Noise Impact on Retrieval**: Character-level recognition errors on scanned documents (such as degraded Vietnamese diacritics in `pdf_scan_02_bien_ban_nghiem_thu.pdf`) reduce both lexical BM25 matching and Cross-Encoder precision, as observed on `Q08` in the M04 benchmark.
4. **Reranker Latency & Evaluation Scope**: Cross-Encoder reranking adds \~205 ms per query over RRF-only search (`244.9 ms` vs `39.9 ms` avg on RTX 3050 6GB, 2026-12-06; set `enable_reranking: false` when lower latency is preferred). Benchmark results reflect 16 queries over 10 synthetic documents (Docker Qdrant) and should be re-validated on target production corpora.
5. **Native-PDF tables are not reconstructed**: only the OCR path rebuilds tables and 2-column reading order. Digital PDF pages are extracted as one text block per page, so tables inside native PDFs reach the chunker as flowing text and do not get table-aware chunking (DOCX and XLSX tables do).
6. **Layout heuristics**: heading, table and 2-column detection for OCR pages is geometric/regex based (e.g. a 2-cell row is a table only when one cell is short), and was validated on synthetic lines and 2 scanned documents, not on a broad corpus.
7. **Authentication is opt-in**: set `API_KEY` to require an `X-API-Key` header on every route except `/health`; when it is unset the API is open (a warning is logged at startup) and `CORS_ALLOW_ORIGINS` defaults to `["*"]`. Set both before exposing the service, since `/rag/query` spends the configured LLM key and `DELETE /documents/{id}` removes data.
8. **External LLM Dependency & Free-Tier Quota**: `POST /rag/query` requires an active OpenAI-compatible API key (`LLM_API_KEY`) or local vLLM server (`LLM_BASE_URL`). The end-to-end baseline (47 questions, [docs/RAG_EVALUATION.md](docs/RAG_EVALUATION.md)) was measured with one free OpenRouter model whose quota of 50 requests/day limits each evaluation run to roughly 15–20 questions per day; RAGAS metrics have not been run yet, and the evaluation set is still an unreviewed draft.
9. **OCR Accuracy on Scanned Pages**: after the reading-order fix of 2026-12-06 the demo scans reach CER 17.47% / WER 57.79%. The remaining error is mostly Vietnamese diacritics dropped by recognition (`Tiêu chun k thut`), which still costs one retrieval query (`Q08`) its Top-1 hit, and tables flattened into Markdown rows. Reading order is heuristic (bands cut at full-width lines, columns read only for prose): layouts unlike the demo invoices, minutes and two-column bulletin have not been tested.
