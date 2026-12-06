"""Background indexing jobs: POST /documents/index/async and GET /jobs/{job_id} (Milestone 07)."""

import io
import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.api.routes.indexing import get_bm25_service, get_embedding_service, get_vector_store
from app.api.routes.jobs import get_index_job_manager
from app.core.config import settings
from app.main import app
from app.services.bm25_service import BM25Service
from app.services.index_jobs import IndexJobManager
from app.services.text_chunker import IntelligentTextChunker

client = TestClient(app)


def _docx_bytes(text: str = "Giá trị hợp đồng là 500.000.000 VNĐ, thanh toán làm hai đợt trong năm.") -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture
def services(tmp_path: Path):
    """Mocked embedder and Qdrant, BM25 in tmp_path, and a fresh job manager for each test."""
    store = MagicMock()
    store.collection_name = "test"
    embedder = MagicMock()
    embedder.embed_texts.side_effect = lambda texts, **kw: [[0.1] * 1024 for _ in texts]
    bm25 = BM25Service(storage_path=str(tmp_path / "bm25.json"))
    manager = IndexJobManager(max_pending=2, history_size=10)

    app.dependency_overrides[get_vector_store] = lambda: store
    app.dependency_overrides[get_embedding_service] = lambda: embedder
    app.dependency_overrides[get_bm25_service] = lambda: bm25
    app.dependency_overrides[get_index_job_manager] = lambda: manager
    try:
        yield {"store": store, "embedder": embedder, "bm25": bm25, "manager": manager}
    finally:
        manager.shutdown()
        app.dependency_overrides.clear()


def _submit(filename: str = "hop_dong.docx", content: bytes = None):
    return client.post(
        "/documents/index/async",
        files={"file": (filename, content if content is not None else _docx_bytes(), "application/octet-stream")},
        data={"enable_ocr": "false"},
    )


def test_async_index_returns_a_job_at_once_and_the_job_indexes_the_document(services):
    content = _docx_bytes()
    res = _submit(content=content)

    assert res.status_code == 202
    job = res.json()
    assert job["status"] in ("queued", "running", "succeeded")
    assert job["filename"] == "hop_dong.docx"

    services["manager"].wait(job["job_id"], timeout=30)
    done = client.get(f"/jobs/{job['job_id']}").json()
    assert done["status"] == "succeeded"
    assert done["stage"] == "done"
    assert done["error"] is None
    # Same result as the synchronous endpoint: content-derived id, chunks in both stores
    assert done["result"]["document_id"] == IntelligentTextChunker.document_id_from_content("hop_dong.docx", content)
    assert done["result"]["total_chunks"] == services["bm25"].total_chunks > 0
    services["store"].upsert_chunks.assert_called_once()


def test_a_document_the_parser_rejects_fails_the_job_with_the_http_status_the_sync_route_uses(services):
    res = _submit(filename="hong.docx", content=b"this is not a zip/docx file")
    job_id = res.json()["job_id"]

    services["manager"].wait(job_id, timeout=30)
    done = client.get(f"/jobs/{job_id}").json()
    assert done["status"] == "failed"
    assert done["result"] is None
    assert done["error"]["status_code"] == 422
    assert done["error"]["detail"]
    assert services["bm25"].total_chunks == 0


def test_unsupported_extension_is_rejected_before_queueing(services):
    res = _submit(filename="ghi_chu.txt", content=b"van ban thuong")

    assert res.status_code == 415
    assert services["manager"].pending_count() == 0


def test_unknown_job_is_404(services):
    assert client.get("/jobs/khong-ton-tai").status_code == 404


def test_jobs_run_one_at_a_time_and_a_full_queue_answers_429(services):
    """OCR and the GPU are not shared safely between threads: one worker, bounded queue."""
    release = threading.Event()
    started = threading.Event()

    def slow_embed(texts, **kw):
        started.set()
        release.wait(timeout=30)
        return [[0.1] * 1024 for _ in texts]

    services["embedder"].embed_texts.side_effect = slow_embed
    try:
        first = _submit(content=_docx_bytes("Tài liệu thứ nhất về hợp đồng dịch vụ công nghệ thông tin.")).json()
        assert started.wait(timeout=30)
        second = _submit(content=_docx_bytes("Tài liệu thứ hai về báo cáo tài chính quý ba.")).json()
        third = _submit(content=_docx_bytes("Tài liệu thứ ba về biên bản nghiệm thu dự án.")).json()

        assert client.get(f"/jobs/{first['job_id']}").json()["status"] == "running"
        assert client.get(f"/jobs/{second['job_id']}").json()["status"] == "queued"
        assert client.get(f"/jobs/{third['job_id']}").json()["status"] == "queued"
        # max_pending=2 queued jobs: the next upload is refused instead of piling up in memory
        assert _submit(content=_docx_bytes("Tài liệu thứ tư.")).status_code == 429
    finally:
        release.set()
    for job in (first, second, third):
        services["manager"].wait(job["job_id"], timeout=30)
        assert client.get(f"/jobs/{job['job_id']}").json()["status"] == "succeeded"


def test_async_indexing_can_be_switched_off(services, monkeypatch):
    monkeypatch.setattr(settings, "ASYNC_INDEXING_ENABLED", False)

    assert _submit().status_code == 404


def test_job_endpoints_require_the_api_key_when_one_is_set(services, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "secret-key")

    assert _submit().status_code == 401
    assert client.get("/jobs/any").status_code == 401
