"""Read-only endpoints behind the web UI workspace: document chunks and the recent job list (M09)."""

from fastapi.testclient import TestClient

from app.api.routes.indexing import get_bm25_service
from app.api.routes.jobs import get_index_job_manager
from app.core.config import settings
from app.main import app
from app.schemas.chunk import TextChunk
from app.services.bm25_service import BM25Service
from app.services.index_jobs import IndexJobManager, JobFailure

client = TestClient(app)


def _chunk(chunk_id: str, document_id: str, filename: str, page, index: int, text: str, kind="paragraph"):
    return TextChunk(
        chunk_id=chunk_id, document_id=document_id, filename=filename, page=page, chunk_index=index,
        content_type=kind, text=text, token_count=len(text.split()),
    )


def _bm25(tmp_path) -> BM25Service:
    bm25 = BM25Service(storage_path=str(tmp_path / "bm25.json"))
    bm25.index_chunks(
        [
            _chunk("a3", "doc_a", "hop_dong.pdf", 2, 2, "Điều 3. Thanh toán hai đợt"),
            _chunk("a1", "doc_a", "hop_dong.pdf", 1, 0, "HỢP ĐỒNG DỊCH VỤ", "heading"),
            _chunk("a2", "doc_a", "hop_dong.pdf", 1, 1, "| Hạng mục | Giá |", "table"),
        ],
        "doc_a",
    )
    bm25.index_chunks([_chunk("b1", "doc_b", "ngan_sach.xlsx", None, 0, "Ngân sách 2026", "sheet")], "doc_b")
    return bm25


def _get(path: str, bm25: BM25Service, **kwargs):
    app.dependency_overrides[get_bm25_service] = lambda: bm25
    try:
        return client.get(path, **kwargs)
    finally:
        app.dependency_overrides.pop(get_bm25_service, None)


def test_document_chunks_come_back_in_reading_order_with_their_text(tmp_path):
    res = _get("/documents/doc_a/chunks", _bm25(tmp_path))

    assert res.status_code == 200
    body = res.json()
    assert body["document_id"] == "doc_a" and body["filename"] == "hop_dong.pdf"
    assert body["total_chunks"] == 3
    assert [c["chunk_id"] for c in body["chunks"]] == ["a1", "a2", "a3"]
    assert body["chunks"][1] | {"text": None} == {
        "chunk_id": "a2", "chunk_index": 1, "page": 1, "content_type": "table", "text": None, "token_count": 6,
    }
    assert body["chunks"][2]["text"] == "Điều 3. Thanh toán hai đợt"
    assert body["pages"] == 2


def test_chunks_of_an_unknown_document_are_a_404(tmp_path):
    assert _get("/documents/no_such_doc/chunks", _bm25(tmp_path)).status_code == 404


def test_document_chunks_need_the_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "secret-key")
    bm25 = _bm25(tmp_path)
    assert _get("/documents/doc_a/chunks", bm25).status_code == 401
    assert _get("/documents/doc_a/chunks", bm25, headers={"X-API-Key": "secret-key"}).status_code == 200


def test_document_chunks_can_be_switched_off(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DOCUMENT_CHUNKS_API_ENABLED", False)
    assert _get("/documents/doc_a/chunks", _bm25(tmp_path)).status_code == 404


def test_job_list_shows_recent_jobs_newest_first_with_the_pending_count():
    manager = IndexJobManager(max_pending=5, history_size=10, store_path="")
    app.dependency_overrides[get_index_job_manager] = lambda: manager
    try:
        first = manager.submit("a.docx", lambda report: {"document_id": "d1", "filename": "a.docx", "total_segments": 1,
                                                           "total_chunks": 1, "vector_dimension": 1024,
                                                           "processing_time_ms": 1.0, "collection_name": "c",
                                                           "status": "indexed"})

        def broken(report):
            raise JobFailure(422, "Cannot open document")

        second = manager.submit("b.pdf", broken)
        assert manager.wait(first.job_id, 10) and manager.wait(second.job_id, 10)

        res = client.get("/jobs")
        limited = client.get("/jobs", params={"limit": 1})
    finally:
        app.dependency_overrides.pop(get_index_job_manager, None)
        manager.shutdown()

    assert res.status_code == 200
    body = res.json()
    assert [j["filename"] for j in body["jobs"]] == ["b.pdf", "a.docx"]
    assert [j["status"] for j in body["jobs"]] == ["failed", "succeeded"]
    assert body["pending"] == 0
    assert [j["filename"] for j in limited.json()["jobs"]] == ["b.pdf"]


def test_job_list_is_off_with_background_indexing(monkeypatch):
    monkeypatch.setattr(settings, "ASYNC_INDEXING_ENABLED", False)
    assert client.get("/jobs").status_code == 404
