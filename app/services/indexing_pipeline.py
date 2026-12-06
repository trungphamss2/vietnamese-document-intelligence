"""Parse, chunk, embed and store one document: shared by POST /documents/index and background jobs (M07)."""

import time
from typing import Callable, Optional

from app.core.config import settings
from app.schemas.chunk import ChunkingConfig, IndexResponse
from app.services.bm25_service import BM25Service
from app.services.document_parser import DocumentParser
from app.services.embedding_service import EmbeddingService
from app.services.text_chunker import IntelligentTextChunker
from app.services.vector_store import QdrantVectorStore

StageCallback = Callable[[str], None]


def index_document_content(
    *,
    filename: str,
    content: bytes,
    parser: DocumentParser,
    embedder: EmbeddingService,
    vector_store: QdrantVectorStore,
    bm25_service: BM25Service,
    document_id: Optional[str] = None,
    enable_ocr: bool = True,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    on_stage: Optional[StageCallback] = None,
) -> IndexResponse:
    """Index one uploaded document into Qdrant and BM25 from the same chunks.

    Domain errors (unsupported type, empty, encrypted, corrupted, OCR, embedding, Qdrant, BM25) are raised
    unchanged; the caller decides how to report them. `on_stage` is told "parsing", "chunking",
    "embedding" and "storing" as the work progresses.
    """
    report = on_stage or (lambda _stage: None)
    start_time = time.perf_counter()

    report("parsing")
    parsed_doc = parser.parse(filename=filename, content=content, enable_ocr=enable_ocr)

    report("chunking")
    config = ChunkingConfig(
        chunk_size=settings.CHUNK_SIZE if chunk_size is None else chunk_size,
        chunk_overlap=settings.CHUNK_OVERLAP if chunk_overlap is None else chunk_overlap,
        min_chunk_size=settings.MIN_CHUNK_SIZE,
        merge_tail_below=settings.CHUNK_MERGE_TAIL_BELOW,
    )
    chunker = IntelligentTextChunker(config=config)
    doc_id = document_id or IntelligentTextChunker.document_id_from_content(filename, content)
    chunks = chunker.chunk_document(document=parsed_doc, document_id=doc_id)

    if not chunks:
        # Empty document text: remove any stale entries of this document from both stores
        report("storing")
        vector_store.delete_by_document_id(doc_id)
        bm25_service.delete_by_document_id(doc_id)
        return IndexResponse(
            document_id=doc_id,
            filename=filename,
            total_segments=parsed_doc.total_segments,
            total_chunks=0,
            vector_dimension=settings.EMBEDDING_DIM,
            processing_time_ms=round((time.perf_counter() - start_time) * 1000, 2),
            collection_name=vector_store.collection_name,
            status="indexed_empty",
        )

    report("embedding")
    vectors = embedder.embed_texts(texts=[c.text for c in chunks])

    # Qdrant upsert + BM25 indexing from the same chunks (both replace the document's previous chunks)
    report("storing")
    vector_store.upsert_chunks(chunks=chunks, vectors=vectors, document_id=doc_id)
    bm25_service.index_chunks(chunks=chunks, document_id=doc_id)

    return IndexResponse(
        document_id=doc_id,
        filename=filename,
        total_segments=parsed_doc.total_segments,
        total_chunks=len(chunks),
        vector_dimension=len(vectors[0]) if vectors else settings.EMBEDDING_DIM,
        processing_time_ms=round((time.perf_counter() - start_time) * 1000, 2),
        collection_name=vector_store.collection_name,
        status="indexed",
    )
