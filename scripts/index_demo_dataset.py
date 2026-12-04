"""Index the 10 demo documents into Qdrant and BM25 the same way POST /documents/index does.

Both stores receive the same chunks (same chunk_ids) in one pass, so hybrid search fuses them correctly.
Re-running replaces each document's previous chunks (document_id = "doc_<file stem>").

Usage:  python scripts/index_demo_dataset.py
"""

import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.services.bm25_service import BM25Service  # noqa: E402
from app.services.document_parser import DocumentParser  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.text_chunker import IntelligentTextChunker  # noqa: E402
from app.services.vector_store import QdrantVectorStore  # noqa: E402

RAW_DIR = PROJECT_ROOT / "data" / "raw"
SUPPORTED = {".pdf", ".docx", ".xlsx"}


def demo_files() -> list[Path]:
    return sorted(p for p in RAW_DIR.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED)


def index_demo_dataset() -> int:
    parser = DocumentParser()
    chunker = IntelligentTextChunker()
    embedder = EmbeddingService.get_instance()
    vector_store = QdrantVectorStore.get_instance()
    bm25 = BM25Service.get_instance()

    total_chunks = 0
    for path in demo_files():
        start = time.perf_counter()
        doc_id = f"doc_{path.stem}"
        parsed = parser.parse(filename=path.name, content=path.read_bytes(), enable_ocr=True)
        chunks = chunker.chunk_document(parsed, document_id=doc_id)
        if chunks:
            vectors = embedder.embed_texts([c.text for c in chunks])
            vector_store.upsert_chunks(chunks=chunks, vectors=vectors, document_id=doc_id)
            bm25.index_chunks(chunks=chunks, document_id=doc_id)
        else:
            vector_store.delete_by_document_id(doc_id)
            bm25.delete_by_document_id(doc_id)
        total_chunks += len(chunks)
        print(f"  {path.name}: {len(chunks)} chunks ({time.perf_counter() - start:.1f}s)", flush=True)

    print(
        f"Indexed {total_chunks} chunks. Qdrant '{vector_store.collection_name}': "
        f"{vector_store.client.count(vector_store.collection_name).count} points, BM25: {bm25.total_chunks} chunks."
    )
    return total_chunks


if __name__ == "__main__":
    index_demo_dataset()
