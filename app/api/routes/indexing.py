"""API endpoints for document indexing, vector retrieval, and deletion (Milestone 03)."""

import time
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.uploads import read_upload_limited
from app.core.config import settings
from app.core.exceptions import (
    BM25Error,
    ChunkingError,
    DocumentParserException,
    EmbeddingEngineError,
    EmptyFileError,
    HybridSearchError,
    OCREngineError,
    RerankerError,
    UnsupportedFileTypeError,
    VectorStoreError,
)
from app.schemas.chunk import (
    DeleteDocumentResponse,
    DocumentChunk,
    DocumentChunksResponse,
    DocumentListResponse,
    HybridSearchRequest,
    HybridSearchResponse,
    IndexResponse,
    SearchRequest,
    SearchResponse,
)
from app.services.bm25_service import BM25Service, get_bm25_service
from app.services.document_parser import DocumentParser
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.hybrid_search_service import HybridSearchService, get_hybrid_search_service
from app.services.indexing_pipeline import index_document_content
from app.services.vector_store import QdrantVectorStore, get_vector_store

router = APIRouter(tags=["Indexing & Search"])


def get_document_parser() -> DocumentParser:
    """Dependency provider for DocumentParser."""
    return DocumentParser()



@router.post(
    "/documents/index",
    response_model=IndexResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Parse, chunk, embed, and index a document into Qdrant",
    description=(
        "Uploads a PDF, DOCX, or XLSX document, extracts structured segments, "
        "chunks content intelligently, computes dense vectors using BAAI/bge-m3, "
        "and stores vectors and payloads into Qdrant collection."
    ),
)
def index_document(
    file: UploadFile = File(..., description="Document file (PDF, DOCX, XLSX)"),
    document_id: Optional[str] = Form(
        default=None,
        description="Optional custom document_id. If omitted, a deterministic ID is generated.",
    ),
    enable_ocr: bool = Form(
        default=True,
        description="Enable OCR for scanned pages or images without text",
    ),
    chunk_size: Optional[int] = Form(
        default=None,
        ge=50,
        description="Target chunk size in characters (default from config)",
    ),
    chunk_overlap: Optional[int] = Form(
        default=None,
        ge=0,
        description="Overlap size between chunks (default from config)",
    ),
    parser: DocumentParser = Depends(get_document_parser),
    embedder: EmbeddingService = Depends(get_embedding_service),
    vector_store: QdrantVectorStore = Depends(get_vector_store),
    bm25_service: BM25Service = Depends(get_bm25_service),
) -> IndexResponse:
    """Parse, chunk, embed and index an uploaded document."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename cannot be empty.",
        )

    # Read document content in chunks (413 when too large, 400 when empty)
    content = read_upload_limited(file)

    try:
        return index_document_content(
            filename=file.filename,
            content=content,
            parser=parser,
            embedder=embedder,
            vector_store=vector_store,
            bm25_service=bm25_service,
            document_id=document_id,
            enable_ocr=enable_ocr,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    except DocumentParserException as exc:
        raise HTTPException(status_code=indexing_error_status(exc), detail=exc.message)


# Infrastructure failures are server errors; other domain errors describe a bad document
_SERVER_ERRORS = (
    OCREngineError,
    EmbeddingEngineError,
    VectorStoreError,
    BM25Error,
    ChunkingError,
)


def indexing_error_status(exc: DocumentParserException) -> int:
    """HTTP status for a domain error raised while indexing a document (sync route and background jobs)."""
    if isinstance(exc, UnsupportedFileTypeError):
        return status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    if isinstance(exc, EmptyFileError):
        return status.HTTP_400_BAD_REQUEST
    if isinstance(exc, _SERVER_ERRORS):
        return status.HTTP_500_INTERNAL_SERVER_ERROR
    # Encrypted, corrupted or otherwise unreadable documents
    return status.HTTP_422_UNPROCESSABLE_CONTENT


@router.post(
    "/search/vector",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Perform semantic vector search against indexed document chunks",
    description="Embeds natural language query using BGE-M3 and searches Qdrant for top matching chunks.",
)
def search_vector(
    request: SearchRequest,
    embedder: EmbeddingService = Depends(get_embedding_service),
    vector_store: QdrantVectorStore = Depends(get_vector_store),
) -> SearchResponse:
    """Execute semantic cosine search on Qdrant."""
    start_time = time.perf_counter()

    if not request.query or not request.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query cannot be empty or blank.",
        )

    query_vec = embedder.embed_query(request.query)
    results = vector_store.search(
        query_vector=query_vec,
        limit=request.limit,
        document_id=request.document_id,
        score_threshold=request.score_threshold,
    )

    duration_ms = (time.perf_counter() - start_time) * 1000
    return SearchResponse(
        query=request.query,
        total_results=len(results),
        results=results,
        search_time_ms=round(duration_ms, 2),
    )


@router.post(
    "/search/hybrid",
    response_model=HybridSearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Perform hybrid search (Dense + BM25 + RRF + Cross-Encoder Reranking)",
    description=(
        "Combines BGE-M3 dense vector search from Qdrant and BM25 sparse keyword search "
        "via Reciprocal Rank Fusion (RRF), optionally reranking candidates with BAAI/bge-reranker-v2-m3."
    ),
)
def search_hybrid(
    request: HybridSearchRequest,
    hybrid_service: HybridSearchService = Depends(get_hybrid_search_service),
) -> HybridSearchResponse:
    """Execute hybrid retrieval pipeline."""
    if not request.query or not request.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query cannot be empty or blank.",
        )

    try:
        return hybrid_service.search_hybrid(request)
    except (HybridSearchError, BM25Error, RerankerError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=exc.message,
        )


@router.get(
    "/documents",
    response_model=DocumentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List indexed documents",
    description="Documents currently available to search and RAG, with their chunk counts.",
)
def list_documents(bm25_service: BM25Service = Depends(get_bm25_service)) -> DocumentListResponse:
    """List indexed documents (read from the BM25 index, which mirrors Qdrant's chunks)."""
    documents = bm25_service.list_documents()
    return DocumentListResponse(total_documents=len(documents), documents=documents)


@router.get(
    "/documents/{document_id}/chunks",
    response_model=DocumentChunksResponse,
    status_code=status.HTTP_200_OK,
    summary="Chunks indexed for one document",
    description="The text the search index holds for a document, in reading order (OCR text for scanned pages). "
    "404 for an unknown document, or when DOCUMENT_CHUNKS_API_ENABLED is off.",
)
def get_document_chunks(
    document_id: str, bm25_service: BM25Service = Depends(get_bm25_service)
) -> DocumentChunksResponse:
    if not settings.DOCUMENT_CHUNKS_API_ENABLED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    stored = bm25_service.document_chunks(document_id)
    if not stored:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Document '{document_id}' is not indexed.")
    chunks = [
        DocumentChunk(
            chunk_id=str(c.get("chunk_id")),
            chunk_index=int(c.get("chunk_index") or 0),
            page=c.get("page"),
            content_type=str(c.get("content_type") or "paragraph"),
            text=str(c.get("text") or ""),
            token_count=c.get("token_count"),
        )
        for c in stored
    ]
    pages = {c.page for c in chunks if c.page is not None}
    return DocumentChunksResponse(
        document_id=document_id,
        filename=str(stored[0].get("filename") or ""),
        total_chunks=len(chunks),
        pages=len(pages) or None,
        chunks=chunks,
    )


@router.delete(
    "/documents/{document_id}",
    response_model=DeleteDocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete all indexed vectors and metadata for a document",
    description="Removes all points associated with the specified document_id from Qdrant and BM25 index.",
)
def delete_document(
    document_id: str,
    vector_store: QdrantVectorStore = Depends(get_vector_store),
    bm25_service: BM25Service = Depends(get_bm25_service),
) -> DeleteDocumentResponse:
    """Delete document points from Qdrant and BM25 index."""
    if not document_id or not document_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="document_id cannot be empty.",
        )

    clean_id = document_id.strip()
    qdrant_count = vector_store.delete_by_document_id(clean_id)
    bm25_count = bm25_service.delete_by_document_id(clean_id)
    return DeleteDocumentResponse(
        document_id=clean_id,
        status="deleted",
        deleted_points=max(qdrant_count, bm25_count),
    )
