"""Web UI served by FastAPI and the document listing it relies on (M09)."""

import re

from fastapi.testclient import TestClient

from app.api.routes.indexing import get_bm25_service
from app.core.config import settings
from app.main import app
from app.schemas.chunk import TextChunk
from app.services.bm25_service import BM25Service

client = TestClient(app)


def _chunk(chunk_id: str, document_id: str, filename: str, page: int) -> TextChunk:
    return TextChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        filename=filename,
        page=page,
        chunk_index=0,
        content_type="paragraph",
        text=f"Nội dung {chunk_id}",
        token_count=3,
    )


def _bm25_with_two_documents(tmp_path) -> BM25Service:
    bm25 = BM25Service(storage_path=str(tmp_path / "bm25.json"))
    bm25.index_chunks([_chunk("a1", "doc_a", "hop_dong.pdf", 1), _chunk("a2", "doc_a", "hop_dong.pdf", 2)], "doc_a")
    bm25.index_chunks([_chunk("b1", "doc_b", "ngan_sach.xlsx", 1)], "doc_b")
    return bm25


def test_list_documents_groups_chunks_by_document(tmp_path):
    bm25 = _bm25_with_two_documents(tmp_path)

    assert bm25.list_documents() == [
        {"document_id": "doc_a", "filename": "hop_dong.pdf", "chunks": 2},
        {"document_id": "doc_b", "filename": "ngan_sach.xlsx", "chunks": 1},
    ]


def test_get_documents_endpoint_lists_indexed_documents(tmp_path):
    bm25 = _bm25_with_two_documents(tmp_path)
    app.dependency_overrides[get_bm25_service] = lambda: bm25
    try:
        res = client.get("/documents")
    finally:
        app.dependency_overrides.pop(get_bm25_service, None)

    assert res.status_code == 200
    body = res.json()
    assert body["total_documents"] == 2
    assert [d["filename"] for d in body["documents"]] == ["hop_dong.pdf", "ngan_sach.xlsx"]


def test_document_listing_requires_the_api_key_when_one_is_set(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "secret-key")
    bm25 = _bm25_with_two_documents(tmp_path)
    app.dependency_overrides[get_bm25_service] = lambda: bm25
    try:
        assert client.get("/documents").status_code == 401
        assert client.get("/documents", headers={"X-API-Key": "secret-key"}).status_code == 200
    finally:
        app.dependency_overrides.pop(get_bm25_service, None)


def test_root_redirects_to_the_web_ui():
    res = client.get("/", follow_redirects=False)

    assert res.status_code in (301, 302, 307, 308)
    assert res.headers["location"].endswith("/ui/")


def test_web_ui_page_is_public_but_holds_no_data(monkeypatch):
    """The page itself needs no key (it only contains the app); every API call it makes does."""
    monkeypatch.setattr(settings, "API_KEY", "secret-key")
    res = client.get("/ui/")

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert "X-API-Key" in client.get("/ui/app.js").text
    assert "secret-key" not in res.text


def test_web_ui_files_are_revalidated_by_the_browser():
    """Without Cache-Control the browser picked its own lifetime from Last-Modified and kept an old
    style.css next to a new index.html after the UI changed (2026-12-06): the page rendered unstyled."""
    for path in ("/ui/", "/ui/index.html", "/ui/style.css", "/ui/app.js"):
        res = client.get(path)

        assert res.status_code == 200, path
        assert res.headers.get("cache-control") == "no-cache", path


def test_web_ui_page_only_references_files_that_exist():
    html = client.get("/ui/").text
    refs = re.findall(r'<(?:link|script)\b[^>]*\b(?:href|src)="([^"]+)"', html)

    assert any(r.startswith("style.css") for r in refs) and any(r.startswith("app.js") for r in refs)
    for ref in refs:
        if ref.startswith(("data:", "http:", "https:", "/")):
            continue
        assert client.get(f"/ui/{ref}").status_code == 200, ref
