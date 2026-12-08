"""Background document indexing: queue a job, then poll its state (Milestone 07).

Indexing a scanned PDF takes minutes (OCR on CPU), longer than a reverse proxy such as a Cloudflare tunnel
keeps a request open (~100 s). POST /documents/index/async answers at once with a job id; the work runs in
one background worker (`app/services/index_jobs.py`) and GET /jobs/{job_id} reports progress and result.
"""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.api.routes.indexing import get_document_parser, indexing_error_status
from app.api.uploads import read_upload_limited
from app.core.config import settings
from app.core.exceptions import DocumentParserException
from app.schemas.jobs import IndexJobListResponse, IndexJobResponse
from app.services.bm25_service import BM25Service, get_bm25_service
from app.services.document_parser import DocumentParser
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.index_jobs import (
    IndexJobManager,
    JobFailure,
    JobQueueFullError,
    StageCallback,
    get_index_job_manager,
)
from app.services.indexing_pipeline import index_document_content
from app.services.vector_store import QdrantVectorStore, get_vector_store

router = APIRouter(tags=["Background Indexing"])


def _require_async_indexing() -> None:
    if not settings.ASYNC_INDEXING_ENABLED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Background indexing is disabled.")


@router.post(
    "/documents/index/async",
    response_model=IndexJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue a document for indexing and return a job id at once",
    description=(
        "Same input and result as POST /documents/index, but the work runs in the background. "
        "Poll GET /jobs/{job_id} until status is 'succeeded' or 'failed'. Jobs run one at a time; "
        "429 when INDEX_JOB_MAX_PENDING jobs are already waiting."
    ),
    dependencies=[Depends(_require_async_indexing)],
)
def index_document_async(
    file: UploadFile = File(..., description="Document file (PDF, DOCX, XLSX)"),
    document_id: Optional[str] = Form(default=None, description="Optional custom document_id"),
    enable_ocr: bool = Form(default=True, description="Enable OCR for scanned pages or images without text"),
    chunk_size: Optional[int] = Form(default=None, ge=50, description="Target chunk size (default from config)"),
    chunk_overlap: Optional[int] = Form(default=None, ge=0, description="Chunk overlap (default from config)"),
    parser: DocumentParser = Depends(get_document_parser),
    embedder: EmbeddingService = Depends(get_embedding_service),
    vector_store: QdrantVectorStore = Depends(get_vector_store),
    bm25_service: BM25Service = Depends(get_bm25_service),
    manager: IndexJobManager = Depends(get_index_job_manager),
) -> IndexJobResponse:
    """Validate the upload, queue the indexing work and return the job's initial state."""
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Filename cannot be empty.")

    # Reject what cannot succeed before it takes a queue slot
    ext = Path(file.filename).suffix.lower()
    if ext not in settings.SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file format '{ext}'. Supported formats are: "
            + ", ".join(sorted(settings.SUPPORTED_EXTENSIONS)),
        )
    content = read_upload_limited(file)
    filename = file.filename

    def work(on_stage: StageCallback):
        try:
            return index_document_content(
                filename=filename,
                content=content,
                parser=parser,
                embedder=embedder,
                vector_store=vector_store,
                bm25_service=bm25_service,
                document_id=document_id,
                enable_ocr=enable_ocr,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                on_stage=on_stage,
            )
        except DocumentParserException as exc:
            raise JobFailure(status_code=indexing_error_status(exc), detail=exc.message) from exc

    try:
        return manager.submit(filename=filename, work=work)
    except JobQueueFullError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))


@router.get(
    "/jobs",
    response_model=IndexJobListResponse,
    summary="Recent background indexing jobs",
    description="Queued, running and recently finished jobs, newest first (at most INDEX_JOB_HISTORY finished ones).",
    dependencies=[Depends(_require_async_indexing)],
)
def list_jobs(
    limit: int = Query(50, ge=1, le=500, description="Maximum number of jobs returned"),
    manager: IndexJobManager = Depends(get_index_job_manager),
) -> IndexJobListResponse:
    return IndexJobListResponse(jobs=manager.recent(limit), pending=manager.pending_count())


@router.get(
    "/jobs/{job_id}",
    response_model=IndexJobResponse,
    summary="State of a background indexing job",
    description=(
        "Job states survive a restart (INDEX_JOB_STORE_PATH); jobs a restart cut off are reported failed (503). "
        "404 once INDEX_JOB_HISTORY newer jobs have finished."
    ),
    dependencies=[Depends(_require_async_indexing)],
)
def get_job(job_id: str, manager: IndexJobManager = Depends(get_index_job_manager)) -> IndexJobResponse:
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job '{job_id}' not found.")
    return job
