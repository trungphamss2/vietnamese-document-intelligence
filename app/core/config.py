"""Application configuration module using Pydantic Settings."""

from pathlib import Path
from typing import List, Optional, Set

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root (the folder that contains app/, data/ and .cache/), so defaults work on any machine
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configuration settings for the application."""

    PROJECT_NAME: str = "Vietnamese Document Intelligence & RAG Platform"
    VERSION: str = "0.1.0"
    DESCRIPTION: str = (
        "Document processing pipeline and REST API for Vietnamese documents "
        "(PDF, DOCX, XLSX)."
    )
    ENVIRONMENT: str = "development"

    # API security. Leave API_KEY empty to disable authentication (local development);
    # when set, clients must send it in the X-API-Key header (/health stays public).
    API_KEY: Optional[str] = None
    # Browser origins allowed by CORS (JSON list in .env, e.g. ["https://app.example.com"])
    CORS_ALLOW_ORIGINS: List[str] = ["*"]

    # Document upload & processing limits (20 MB default)
    MAX_FILE_SIZE_BYTES: int = 20 * 1024 * 1024

    # Supported file extensions
    SUPPORTED_EXTENSIONS: Set[str] = {".pdf", ".docx", ".xlsx"}

    # Background indexing (M07): POST /documents/index/async queues the work and returns a job id at once.
    # One worker runs the jobs in order (OCR is not thread-safe and the GPU is shared); uploads beyond
    # INDEX_JOB_MAX_PENDING waiting jobs are refused with 429. Job states are also written to a SQLite file,
    # so GET /jobs/{job_id} still answers after a restart; jobs a restart cut off are reported failed (503),
    # because their uploaded file only lived in memory. Empty INDEX_JOB_STORE_PATH = memory only.
    ASYNC_INDEXING_ENABLED: bool = True
    INDEX_JOB_MAX_PENDING: int = 10
    INDEX_JOB_HISTORY: int = 100  # finished jobs kept for GET /jobs/{job_id}
    INDEX_JOB_STORE_PATH: str = str(_PROJECT_ROOT / "data" / "index_jobs.sqlite3")

    # M09: load embedding, reranker, Qdrant and BM25 in a background thread when the server starts, so the
    # first question does not wait ~70 s for the models. Off = load on first use.
    PRELOAD_MODELS_ON_STARTUP: bool = True

    # M08: Prometheus metrics at GET /metrics (request counts and latency by route, indexing jobs). The
    # endpoint needs the API key like every other route. Off = /metrics answers 404 and nothing is recorded.
    METRICS_ENABLED: bool = True

    # Web UI document view: GET /documents/{id}/chunks returns the indexed text of a document. Off = 404.
    DOCUMENT_CHUNKS_API_ENABLED: bool = True

    # Level of the application's own log messages (DEBUG, INFO, WARNING, ERROR)
    LOG_LEVEL: str = "INFO"

    # OCR & Vision Layout Configuration (Milestone 02)
    OCR_ENABLED: bool = True
    OCR_LANG: str = "vi"
    OCR_USE_GPU: bool = True
    OCR_DPI: int = 150
    OCR_USE_ORIENTATION_CLASSIFY: bool = True
    OCR_USE_UNWARPING: bool = False
    PADDLE_CACHE_DIR: str = str(_PROJECT_ROOT / ".cache" / "paddlex")
    PADDLE_HOME_DIR: str = str(_PROJECT_ROOT / ".cache" / "paddle")

    # Text Chunking Configuration (Milestone 03)
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 64
    MIN_CHUNK_SIZE: int = 30
    # A segment's last fragment shorter than this is appended to the previous chunk (0 = off), so a
    # closing sentence like "Do đó, ..." keeps the context it concludes
    CHUNK_MERGE_TAIL_BELOW: int = 0
    CHUNK_MAX_TOKENS: int = 512

    # Embedding Configuration (Milestone 03)
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "auto"  # "cuda", "cpu", or "auto"
    EMBEDDING_BATCH_SIZE: int = 4  # Optimized for RTX 3050 6GB
    EMBEDDING_MAX_SEQ_LENGTH: int = 512
    EMBEDDING_DIM: int = 1024
    EMBEDDING_USE_FP16: bool = True
    # Optional explicit snapshot folder; when unset, a complete snapshot in the Hugging Face cache is auto-detected
    LOCAL_SNAPSHOT_PATH: Optional[str] = None

    # Qdrant Vector Database Configuration (Milestone 03)
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_COLLECTION: str = "vietnamese_documents"

    # BM25 Sparse Retrieval Configuration (Milestone 04)
    BM25_STORAGE_PATH: str = str(_PROJECT_ROOT / "data" / "bm25_index.json")
    BM25_K1: float = 1.5
    BM25_B: float = 0.75

    # Hybrid Search & Reciprocal Rank Fusion (RRF) Configuration (Milestone 04)
    RRF_K: int = 60
    RRF_WEIGHT_DENSE: float = 1.0
    RRF_WEIGHT_SPARSE: float = 1.0
    HYBRID_CANDIDATE_LIMIT: int = 20

    # Cross-Encoder Reranker Configuration (Milestone 04)
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_DEVICE: str = "auto"  # "cuda", "cpu", or "auto"
    RERANKER_BATCH_SIZE: int = 8  # Optimized for 6GB VRAM
    RERANKER_MAX_LENGTH: int = 512
    RERANKER_USE_FP16: bool = True
    RERANKER_SNAPSHOT_PATH: Optional[str] = None

    # Agentic RAG & LLM Configuration (Milestone 05)
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_API_KEY: Optional[str] = None
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_TEMPERATURE: float = 0.0
    LLM_MAX_TOKENS: int = 1024
    LLM_TIMEOUT_SECONDS: float = 60.0
    LLM_MAX_RETRIES: int = 2
    RAG_MAX_SUB_QUERIES: int = 4
    RAG_MAX_HOP_ITERATIONS: int = 2
    RAG_MAX_TOOL_CALLS: int = 6
    RAG_DEFAULT_TOP_K: int = 5
    RAG_CANDIDATE_LIMIT: int = 20
    RAG_MAX_EVIDENCE_CHUNKS: int = 10
    RAG_ENABLE_RERANKING: bool = True
    # Contextual compression (M06): drop sentences/table rows the reranker scores as irrelevant
    RAG_ENABLE_CONTEXT_COMPRESSION: bool = False
    RAG_COMPRESSION_THRESHOLD: float = 0.02  # keep units scoring at least this (reranker sigmoid score)
    RAG_COMPRESSION_MIN_KEEP_UNITS: int = 2  # always keep this many best units per chunk
    RAG_COMPRESSION_MIN_CHUNK_CHARS: int = 200  # shorter chunks are sent unchanged
    # Numeric guardrail (M06): every number in an answer must be backed by the cited evidence
    RAG_ENABLE_NUMERIC_GUARDRAIL: bool = False
    # Follow-up hops (M06): missing_query must name the entities (names, codes) found so far
    RAG_SELF_CONTAINED_FOLLOWUP: bool = False
    # Streamed answers: POST /rag/query/stream sends each workflow step as a Server-Sent Event. Off = 404.
    RAG_STREAMING_ENABLED: bool = True
    # In that stream, request the answer generation with stream=true and send its text as it arrives
    # (falls back to one plain call when the provider refuses streaming). Off = steps only, the text at the end.
    RAG_STREAM_ANSWER_TOKENS: bool = True


    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
