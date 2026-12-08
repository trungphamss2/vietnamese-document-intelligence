# Configuration (.env)

Copy the sample environment file `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

## Configuration Options

| Variable | Default Value | Description |
| --- | --- | --- |
| `PROJECT_NAME` | `"Vietnamese Document Intelligence & RAG Platform"` | Application title in Swagger UI |
| `VERSION` | `"0.1.0"` | Current API version |
| `ENVIRONMENT` | `"development"` | Runtime mode (`development`, `staging`, `production`) |
| `MAX_FILE_SIZE_BYTES` | `20971520` | Upload file ceiling in bytes (20 MB) |
| `ASYNC_INDEXING_ENABLED` | `True` | Enable `POST /documents/index/async`, `GET /jobs/{job_id}` and `GET /jobs` (background indexing, M07) |
| `INDEX_JOB_MAX_PENDING` | `10` | Waiting background jobs allowed before uploads are refused with HTTP 429 (each holds its file in memory) |
| `INDEX_JOB_HISTORY` | `100` | Finished jobs kept for `GET /jobs/{job_id}` |
| `INDEX_JOB_STORE_PATH` | `data/index_jobs.sqlite3` | SQLite file that keeps job states across restarts; empty = memory only. An unreadable file is renamed `.corrupt` and a new one started |
| `PRELOAD_MODELS_ON_STARTUP` | `true` | Load embedding, reranker (when `RAG_ENABLE_RERANKING`), Qdrant and BM25 in a background thread at server start, so the first question does not wait ~70 s; a component that fails to load is logged and retried on first use. `false` = load on first use |
| `METRICS_ENABLED` | `true` | Prometheus metrics at `GET /metrics`: request counts and latency by route template, background indexing jobs (see [API.md](API.md#get-metrics-prometheus-m08)). Needs the API key like every route. `false` = `/metrics` answers 404 and nothing is recorded |
| `DOCUMENT_CHUNKS_API_ENABLED` | `true` | `GET /documents/{document_id}/chunks`: the text indexed for a document, shown in the web UI document panel (see [API.md](API.md#get-documentsdocument_idchunks)). Needs the API key like every route. `false` = the route answers 404 and the panel shows only the document's name and id |
| `LOG_LEVEL` | `INFO` | Level of the application's own log messages (`DEBUG`, `INFO`, `WARNING`, `ERROR`), printed to the console next to uvicorn's |
| `OCR_ENABLED` | `True` | Enable OCR for scanned pages without text layers |
| `OCR_LANG` | `"vi"` | PaddleOCR recognition language |
| `OCR_USE_GPU` | `True` | Allow OCR engine to leverage CUDA if available |
| `OCR_DPI` | `150` | DPI rendering for PDF scanned pages |
| `CHUNK_SIZE` | `512` | Target chunk size in characters |
| `CHUNK_OVERLAP` | `64` | Overlap between adjacent text chunks in characters |
| `MIN_CHUNK_SIZE` | `30` | Fragments shorter than this are merged into a neighbouring chunk (never discarded) |
| `CHUNK_MERGE_TAIL_BELOW` | `0` | Append a text segment's last fragment to the previous chunk when it is shorter than this many characters (`0` = off) |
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
| `RAG_SELF_CONTAINED_FOLLOWUP` | `False` | Ask the LLM to write follow-up queries (`missing_query`) with the names and codes already found, not indirect references |
| `RAG_STREAMING_ENABLED` | `True` | `POST /rag/query/stream`: the same question answering as `/rag/query`, sent as Server-Sent Events while it runs (see [API.md](API.md#post-ragquerystream-server-sent-events)). The web UI uses it to show each step and the answer as it is written, and falls back to `/rag/query` when it answers 404. `False` = 404 |
| `RAG_STREAM_ANSWER_TOKENS` | `True` | In that stream, request the answer generation with `stream: true` and send its text as it arrives. No extra LLM call: when the provider refuses streaming before any text, the same request is made once without it (not for a timeout or a used-up quota). `False` = the stream reports the steps and the answer arrives whole at the end. `/rag/query` never streams |

## LLM Provider Setup (OpenAI or Local vLLM)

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

## Model Download & Caching

Both `BAAI/bge-m3` (\~2.27 GB) and `BAAI/bge-reranker-v2-m3` are automatically fetched from Hugging Face on initial run and cached in `~/.cache/huggingface/hub`. In offline environments, set `LOCAL_SNAPSHOT_PATH` (for BGE-M3) and `RERANKER_SNAPSHOT_PATH` (for the reranker) to the respective local snapshot directories.
