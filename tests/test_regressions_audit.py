"""Regression tests for defects found during the code audit.

Each test reproduces one concrete defect that the original suite did not cover.
"""

import io
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from docx import Document
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.core.config import settings
from app.core.exceptions import VectorStoreError
from app.main import app
from app.schemas.chunk import ChunkingConfig, HybridSearchRequest, SearchResultItem, TextChunk
from app.schemas.document import DocumentSegment, SegmentType
from app.services.bm25_service import BM25Service
from app.services.document_parser import DocumentParser
from app.services.hybrid_search_service import HybridSearchService
from app.services.layout_processor import LayoutProcessor
from app.services.ocr_engine import OCRLine, OCRResult
from app.services.text_chunker import IntelligentTextChunker
from app.services.vector_store import QdrantVectorStore

client = TestClient(app)


def _line(text: str, x1: float, y1: float, x2: float, y2: float) -> OCRLine:
    return OCRLine(text=text, confidence=0.99, bbox=[x1, y1, x2, y2])


# ---------------------------------------------------------------------------
# #1 Chunker must never silently drop text
# ---------------------------------------------------------------------------

def _paragraph(text: str) -> DocumentSegment:
    return DocumentSegment(segment_id=1, segment_type=SegmentType.TEXT, text=text, layout_type="paragraph")


def test_chunker_keeps_short_sentence_before_oversize_sentence():
    chunker = IntelligentTextChunker(
        ChunkingConfig(chunk_size=100, chunk_overlap=0, min_chunk_size=30, max_tokens=512)
    )
    long_sentence = "Đây là một câu rất dài " + "từ " * 60 + "kết thúc."
    chunks = chunker.chunk_segment(_paragraph("Mã số thuế: 0312345678. " + long_sentence), "d1", "f.pdf")

    assert "0312345678" in " ".join(c.text for c in chunks)


def test_chunker_keeps_short_tail_sentence():
    chunker = IntelligentTextChunker(
        ChunkingConfig(chunk_size=100, chunk_overlap=0, min_chunk_size=30, max_tokens=512)
    )
    first = "Câu thứ nhất của đoạn văn này có độ dài vừa phải để làm đầy chunk."
    second = "Câu thứ hai " + "dài " * 20 + "xong."  # 97 chars: nearly fills a whole chunk by itself
    assert len(second) < 100
    chunks = chunker.chunk_segment(_paragraph(f"{first} {second} Trân trọng."), "d1", "f.pdf")

    assert len(chunks) >= 2
    assert "Trân trọng." in " ".join(c.text for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


@pytest.mark.parametrize("chunk_size,overlap", [(100, 0), (100, 30), (120, 20), (200, 0), (200, 64)])
def test_chunker_loses_no_sentence_for_any_size_mix(chunk_size, overlap):
    """Every sentence (short, medium or oversize) must survive chunking."""
    chunker = IntelligentTextChunker(
        ChunkingConfig(chunk_size=chunk_size, chunk_overlap=overlap, min_chunk_size=30, max_tokens=512)
    )
    lengths = [0, 85, 6, 40, 150, 12, 70, 28, 95, 8, 210, 45, 3]
    sentences = []
    for i in range(52):
        marker = f"S{i:03d}"
        filler = "x" * max(0, lengths[i % len(lengths)])
        sentences.append(f"{marker} {filler}.")
    chunks = chunker.chunk_segment(_paragraph(" ".join(sentences)), "d1", "f.pdf")
    joined = " ".join(c.text for c in chunks)

    missing = [f"S{i:03d}" for i in range(52) if f"S{i:03d}" not in joined]
    assert not missing, f"sentences lost during chunking: {missing}"
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


# ---------------------------------------------------------------------------
# #2 / #4 Layout: duplicated lines and 2-column text mistaken for tables
# ---------------------------------------------------------------------------

def _two_column_page() -> list:
    lines = [_line("BẢN TIN CÔNG NGHỆ SỐ THÁNG MƯỜI", 50, 20, 500, 50)]
    for i in range(4):
        y = 100 + i * 30
        lines.append(_line(f"Trái dòng {i + 1}: trí tuệ nhân tạo đang thay đổi doanh nghiệp", 50, y, 280, y + 20))
        lines.append(_line(f"Phải dòng {i + 1}: hạ tầng đám mây giúp giảm chi phí vận hành", 320, y, 550, y + 20))
    return lines


def test_centered_page_number_is_not_duplicated_on_two_column_page():
    lines = _two_column_page() + [_line("- 1 -", 285, 800, 315, 820)]
    ordered = LayoutProcessor._sort_reading_order(lines)

    assert [l.text for l in ordered].count("- 1 -") == 1
    assert len(ordered) == len(lines)
    assert ordered[0].text.startswith("BẢN TIN")
    assert ordered[-1].text == "- 1 -"


def test_two_column_text_is_not_classified_as_table():
    segments, _ = LayoutProcessor.process_ocr_page(
        OCRResult(lines=_two_column_page(), full_text=""), page_number=1
    )

    assert not [s for s in segments if s.segment_type == SegmentType.TABLE]
    text = "\n".join(s.text for s in segments)
    assert text.index("Trái dòng 4") < text.index("Phải dòng 1")


def test_short_two_cell_rows_are_still_a_table():
    lines = [
        _line("Mã số thuế", 50, 100, 200, 125),
        _line("0312345678", 300, 100, 450, 125),
        _line("Tổng tiền", 50, 140, 200, 165),
        _line("55.000.000", 300, 140, 450, 165),
    ]
    segments, _ = LayoutProcessor.process_ocr_page(OCRResult(lines=lines, full_text=""), page_number=1)

    assert [s.segment_type for s in segments] == [SegmentType.TABLE]
    assert segments[0].table_data == [["Mã số thuế", "0312345678"], ["Tổng tiền", "55.000.000"]]


# ---------------------------------------------------------------------------
# #3 Heading classification must be case-aware
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "text",
    [
        "Hợp đồng này có hiệu lực kể từ ngày ký và được lập thành hai bản.",
        "1. mua hàng hóa theo đơn đặt hàng số 12",
        "Báo cáo cho thấy doanh thu tăng 12% so với quý trước.",
        "2. Bên B cam kết bảo mật toàn bộ dữ liệu, mã nguồn và tài liệu kỹ thuật của Bên A theo quy định.",
    ],
)
def test_ordinary_sentences_are_not_headings(text):
    assert LayoutProcessor._classify_single_line(_line(text, 0, 0, 100, 20)) == "paragraph"


@pytest.mark.parametrize(
    "text",
    [
        "ĐIỀU 3. PHẠM VI CUNG CẤP DỊCH VỤ",
        "Điều 1. Phạm vi điều chỉnh",
        "CHƯƠNG II",
        "HỢP ĐỒNG DỊCH VỤ CÔNG NGHỆ THÔNG TIN",
        "BIÊN BẢN NGHIỆM THU",
        "1. GIỚI THIỆU",
        "1. Giới thiệu chung",
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
    ],
)
def test_real_headings_are_still_headings(text):
    assert LayoutProcessor._classify_single_line(_line(text, 0, 0, 100, 20)) == "heading"


# ---------------------------------------------------------------------------
# #5 Vector store deletion must report the true number of deleted points
# ---------------------------------------------------------------------------

def _memory_store() -> QdrantVectorStore:
    store = QdrantVectorStore.__new__(QdrantVectorStore)
    store.host = "memory"
    store.port = 0
    store.collection_name = "regression_" + uuid.uuid4().hex[:6]
    store.client = QdrantClient(":memory:")
    store.ensure_collection()
    return store


def _chunks(doc_id: str, n: int) -> list:
    return [
        TextChunk(
            chunk_id=str(uuid.uuid4()),
            document_id=doc_id,
            filename="x.pdf",
            page=1,
            chunk_index=i,
            content_type="paragraph",
            text=f"Nội dung đoạn số {i}",
        )
        for i in range(n)
    ]


def test_delete_returns_real_point_count():
    store = _memory_store()
    store.upsert_chunks(_chunks("doc_a", 3), [[0.1 + i * 0.01] * 1024 for i in range(3)], "doc_a")
    store.upsert_chunks(_chunks("doc_b", 2), [[0.3 + i * 0.01] * 1024 for i in range(2)], "doc_b")

    assert store.delete_by_document_id("doc_a") == 3
    assert store.delete_by_document_id("doc_a") == 0
    assert store.delete_by_document_id("never_existed") == 0
    assert len(store.search([0.3] * 1024, limit=10, document_id="doc_b")) == 2


def test_delete_failure_is_not_swallowed():
    store = _memory_store()
    store.client = MagicMock()
    store.client.count.side_effect = RuntimeError("qdrant down")
    store.client.delete.side_effect = RuntimeError("qdrant down")

    with pytest.raises(VectorStoreError):
        store.delete_by_document_id("doc_a")
    # Re-indexing must fail loudly instead of leaving stale duplicate points behind
    with pytest.raises(VectorStoreError):
        store.upsert_chunks(_chunks("doc_a", 1), [[0.1] * 1024], "doc_a")


# ---------------------------------------------------------------------------
# #6 DOCX headings and tables must be recognised
# ---------------------------------------------------------------------------

def test_docx_heading_style_is_detected():
    doc = Document()
    doc.add_heading("QUY CHẾ NỘI BỘ", level=0)
    doc.add_heading("CHƯƠNG I: QUY ĐỊNH CHUNG", level=1)
    doc.add_paragraph("Điều 1. Phạm vi điều chỉnh của quy chế này.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Cấp bậc", "Lương"
    table.cell(1, 0).text, table.cell(1, 1).text = "Level 1", "25,000,000"
    buf = io.BytesIO()
    doc.save(buf)

    result = DocumentParser.parse("quy_che.docx", buf.getvalue())

    assert [s.layout_type for s in result.segments] == ["heading", "heading", "paragraph", "table"]

    chunks = IntelligentTextChunker().chunk_document(result, document_id="d")
    assert [c.content_type for c in chunks][:2] == ["heading", "heading"]


# ---------------------------------------------------------------------------
# #7 document_id must depend on the file content, not just its size
# ---------------------------------------------------------------------------

def test_document_id_from_content_distinguishes_same_size_files():
    a = IntelligentTextChunker.document_id_from_content("bao_cao.pdf", b"AAAA")
    b = IntelligentTextChunker.document_id_from_content("bao_cao.pdf", b"BBBB")

    assert a != b
    assert a == IntelligentTextChunker.document_id_from_content("bao_cao.pdf", b"AAAA")
    assert a != IntelligentTextChunker.document_id_from_content("khac.pdf", b"AAAA")


def _docx_bytes() -> bytes:
    doc = Document()
    doc.add_paragraph("Giá trị hợp đồng là 500.000.000 VNĐ, thanh toán làm hai đợt trong năm.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture
def index_overrides(tmp_path: Path):
    from app.api.routes.indexing import get_bm25_service, get_embedding_service, get_vector_store

    captured = {}
    store = MagicMock()
    store.collection_name = "test"
    store.upsert_chunks.side_effect = lambda chunks, vectors, document_id: captured.setdefault("doc_id", document_id)
    embedder = MagicMock()
    embedder.embed_texts.side_effect = lambda texts, **kw: [[0.1] * 1024 for _ in texts]
    bm25 = BM25Service(storage_path=str(tmp_path / "bm25.json"))

    app.dependency_overrides[get_vector_store] = lambda: store
    app.dependency_overrides[get_embedding_service] = lambda: embedder
    app.dependency_overrides[get_bm25_service] = lambda: bm25
    try:
        yield captured
    finally:
        app.dependency_overrides.clear()


def test_index_endpoint_derives_document_id_from_content(index_overrides):
    content = _docx_bytes()
    res = client.post(
        "/documents/index",
        files={"file": ("hop_dong.docx", content, "application/octet-stream")},
        data={"enable_ocr": "false"},
    )

    assert res.status_code == 201
    assert res.json()["document_id"] == IntelligentTextChunker.document_id_from_content("hop_dong.docx", content)


@pytest.mark.parametrize("form", [{"chunk_size": "10"}, {"chunk_overlap": "-1"}])
def test_index_endpoint_rejects_invalid_chunk_config_with_422(index_overrides, form):
    res = client.post(
        "/documents/index",
        files={"file": ("hop_dong.docx", _docx_bytes(), "application/octet-stream")},
        data={"enable_ocr": "false", **form},
    )

    assert res.status_code == 422


# ---------------------------------------------------------------------------
# #8 Settings must actually act as defaults for retrieval parameters
# ---------------------------------------------------------------------------

def _dense_item(chunk_id: str = "c1") -> SearchResultItem:
    return SearchResultItem(
        chunk_id=chunk_id, document_id="d", filename="f.pdf", page=1, chunk_index=0,
        content_type="paragraph", text="nội dung", score=0.9,
    )


def _hybrid_service(tmp_path: Path):
    embedder = MagicMock()
    embedder.embed_query.return_value = [0.1] * 1024
    store = MagicMock()
    store.search.return_value = [_dense_item()]
    bm25 = BM25Service(storage_path=str(tmp_path / "b.json"))
    return HybridSearchService(embedder=embedder, vector_store=store, bm25_service=bm25, reranker_service=MagicMock()), store


def test_rrf_settings_are_used_when_request_omits_them(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "RRF_K", 10)
    monkeypatch.setattr(settings, "RRF_WEIGHT_DENSE", 2.0)
    monkeypatch.setattr(settings, "HYBRID_CANDIDATE_LIMIT", 3)
    service, store = _hybrid_service(tmp_path)

    res = service.search_hybrid(HybridSearchRequest(query="nội dung", enable_reranking=False))

    assert res.results[0].rrf_score == pytest.approx(2.0 / 11)
    assert store.search.call_args.kwargs["limit"] == 3


def test_explicit_request_values_override_settings(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "RRF_K", 10)
    service, store = _hybrid_service(tmp_path)

    res = service.search_hybrid(
        HybridSearchRequest(query="nội dung", enable_reranking=False, rrf_k=60, dense_weight=1.0, candidate_limit=5)
    )

    assert res.results[0].rrf_score == pytest.approx(1.0 / 61)
    assert store.search.call_args.kwargs["limit"] == 5


def test_rag_defaults_come_from_settings(monkeypatch):
    from app.schemas.chunk import HybridSearchResponse
    from app.schemas.rag import RAGQueryRequest
    from app.services.agentic_rag_service import AgenticRAGService

    monkeypatch.setattr(settings, "RAG_DEFAULT_TOP_K", 7)
    monkeypatch.setattr(settings, "RAG_CANDIDATE_LIMIT", 11)
    monkeypatch.setattr(settings, "RAG_ENABLE_RERANKING", False)

    hybrid = MagicMock()
    hybrid.search_hybrid.return_value = HybridSearchResponse(
        query="q", total_results=0, results=[], dense_candidates_count=0, sparse_candidates_count=0,
        fused_candidates_count=0, rerank_applied=False, search_time_ms=1.0,
    )
    llm = MagicMock()
    llm.model = "m"
    llm.chat_completion.return_value = '{"route": "simple", "sub_queries": ["q"]}'

    AgenticRAGService(llm_client=llm, hybrid_search_service=hybrid).answer_query(RAGQueryRequest(query="q"))

    sent = hybrid.search_hybrid.call_args.args[0]
    assert (sent.top_k, sent.candidate_limit, sent.enable_reranking) == (7, 11, False)


# ---------------------------------------------------------------------------
# Operational robustness: event loop, upload limits, error reporting
# ---------------------------------------------------------------------------

def test_blocking_routes_do_not_run_on_the_event_loop():
    """Handlers doing OCR / embedding / LLM calls must be plain `def` so FastAPI runs them in a thread."""
    import inspect

    from app.api.routes import documents, indexing, rag

    blocking = [
        documents.parse_document_endpoint,
        indexing.index_document,
        indexing.search_vector,
        indexing.search_hybrid,
        indexing.delete_document,
        rag.rag_query,
    ]
    assert not [f.__name__ for f in blocking if inspect.iscoroutinefunction(f)]


def test_index_endpoint_enforces_upload_size_limit(monkeypatch, index_overrides):
    monkeypatch.setattr(settings, "MAX_FILE_SIZE_BYTES", 1024)
    res = client.post(
        "/documents/index",
        files={"file": ("big.docx", b"x" * 2048, "application/octet-stream")},
    )

    assert res.status_code == 413
    assert "exceeds maximum allowed limit" in res.json()["detail"]


def test_parse_endpoint_logs_and_returns_500_on_unexpected_error(monkeypatch, caplog):
    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(DocumentParser, "parse", boom)
    with caplog.at_level("ERROR"):
        res = client.post("/documents/parse", files={"file": ("a.docx", b"data", "application/octet-stream")})

    assert res.status_code == 500
    assert "secret internal detail" not in res.text  # never leak internals to the client
    assert "secret internal detail" in caplog.text  # but the traceback is logged server-side


def test_domain_error_raised_by_a_dependency_becomes_clean_500():
    from app.api.routes.indexing import get_vector_store

    def qdrant_down():
        raise VectorStoreError("Could not connect to Qdrant")

    app.dependency_overrides[get_vector_store] = qdrant_down
    try:
        res = client.delete("/documents/some_doc")
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 500
    assert res.json() == {"detail": "Could not connect to Qdrant"}


# ---------------------------------------------------------------------------
# Thread safety (routes now run in a worker-thread pool)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "module_name,class_name",
    [
        ("app.services.embedding_service", "EmbeddingService"),
        ("app.services.vector_store", "QdrantVectorStore"),
        ("app.services.ocr_engine", "VietnameseOCREngine"),
    ],
)
def test_singletons_are_created_once_under_concurrency(monkeypatch, module_name, class_name):
    import importlib
    import threading
    import time

    cls = getattr(importlib.import_module(module_name), class_name)
    created = []

    def slow_init(self, *args, **kwargs):
        created.append(self)
        time.sleep(0.05)  # widen the race window

    monkeypatch.setattr(cls, "__init__", slow_init)
    monkeypatch.setattr(cls, "_instance", None)

    instances = []
    threads = [threading.Thread(target=lambda: instances.append(cls.get_instance())) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(created) == 1
    assert len({id(i) for i in instances}) == 1


def test_llm_client_singleton_is_created_once_under_concurrency(monkeypatch):
    import threading
    import time

    from app.services import llm_service

    created = []

    class SlowClient:
        def __init__(self):
            created.append(self)
            time.sleep(0.05)

    monkeypatch.setattr(llm_service, "OpenAICompatibleLLMClient", SlowClient)
    monkeypatch.setattr(llm_service, "_LLM_SINGLETON", None)

    threads = [threading.Thread(target=llm_service.get_llm_client) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(created) == 1


def test_ocr_inference_is_serialized_across_threads():
    import threading
    import time

    from app.services.ocr_engine import VietnameseOCREngine

    state = {"active": 0, "max_active": 0}
    guard = threading.Lock()

    class FakePaddle:
        def predict(self, path):
            with guard:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
            time.sleep(0.05)
            with guard:
                state["active"] -= 1
            return [{"rec_texts": ["abc"], "rec_scores": [0.9], "dt_polys": [[[0, 0], [10, 0], [10, 5], [0, 5]]]}]

    engine = VietnameseOCREngine.__new__(VietnameseOCREngine)
    engine._ocr = FakePaddle()
    engine.device = "cpu"

    threads = [threading.Thread(target=engine.recognize, args=(b"\x89PNG fake",)) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert state["max_active"] == 1


def test_bm25_preserves_corrupt_index_instead_of_overwriting(tmp_path: Path):
    path = tmp_path / "bm25.json"
    path.write_text("{not valid json", encoding="utf-8")

    bm25 = BM25Service(storage_path=str(path))
    assert bm25.total_chunks == 0

    bm25.index_chunks(_chunks("doc_x", 1), document_id="doc_x")

    assert (tmp_path / "bm25.corrupt").read_text(encoding="utf-8") == "{not valid json"
    assert BM25Service(storage_path=str(path)).total_chunks == 1


# ---------------------------------------------------------------------------
# Agentic RAG: shared service and honest failure reporting
# ---------------------------------------------------------------------------

def _rag_hit(chunk_id: str):
    from app.schemas.chunk import HybridSearchResultItem

    return HybridSearchResultItem(
        chunk_id=chunk_id, document_id="d", filename="f.pdf", page=1, content_type="paragraph",
        text="Thời hạn hợp đồng là 12 tháng.", score=0.9, rrf_score=0.03,
    )


def _rag_response(items):
    from app.schemas.chunk import HybridSearchResponse

    return HybridSearchResponse(
        query="q", total_results=len(items), results=items, dense_candidates_count=0,
        sparse_candidates_count=0, fused_candidates_count=0, rerank_applied=False, search_time_ms=1.0,
    )


def _rag_llm(*json_replies):
    llm = MagicMock()
    llm.model = "m"
    llm.chat_completion.side_effect = list(json_replies)
    return llm


def test_agentic_rag_service_dependency_is_shared():
    from app.services.agentic_rag_service import get_agentic_rag_service

    assert get_agentic_rag_service() is get_agentic_rag_service()


def test_retrieval_outage_is_reported_not_masked_as_missing_evidence():
    from app.core.exceptions import AgenticRAGError
    from app.schemas.rag import RAGQueryRequest
    from app.services.agentic_rag_service import AgenticRAGService

    hybrid = MagicMock()
    hybrid.search_hybrid.side_effect = RuntimeError("qdrant unreachable")
    service = AgenticRAGService(
        llm_client=_rag_llm('{"route": "simple", "sub_queries": ["q"]}'), hybrid_search_service=hybrid
    )

    with pytest.raises(AgenticRAGError, match="Hybrid retrieval failed"):
        service.answer_query(RAGQueryRequest(query="q"))


def test_rag_endpoint_returns_500_on_retrieval_outage():
    from app.services.agentic_rag_service import AgenticRAGService, get_agentic_rag_service

    hybrid = MagicMock()
    hybrid.search_hybrid.side_effect = RuntimeError("qdrant unreachable")
    service = AgenticRAGService(
        llm_client=_rag_llm('{"route": "simple", "sub_queries": ["q"]}'), hybrid_search_service=hybrid
    )
    app.dependency_overrides[get_agentic_rag_service] = lambda: service
    try:
        res = client.post("/rag/query", json={"query": "q"})
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 500


def test_partial_retrieval_failure_still_answers_from_remaining_sub_queries():
    from app.schemas.rag import RAGQueryRequest
    from app.services.agentic_rag_service import AgenticRAGService

    hybrid = MagicMock()
    hybrid.search_hybrid.side_effect = [RuntimeError("transient"), _rag_response([_rag_hit("c1")])]
    llm = _rag_llm(
        '{"route": "multi_hop", "sub_queries": ["một", "hai"]}',
        '{"answer": "12 tháng", "cited_chunk_ids": ["c1"], "insufficient_evidence": false, "missing_query": null}',
    )

    res = AgenticRAGService(llm_client=llm, hybrid_search_service=hybrid).answer_query(RAGQueryRequest(query="q"))

    assert res.status == "answered"
    assert [c.chunk_id for c in res.citations] == ["c1"]


# ---------------------------------------------------------------------------
# Offline model snapshot resolution
# ---------------------------------------------------------------------------

def test_find_local_snapshot_ignores_incomplete_snapshots(tmp_path: Path):
    import os
    import time

    from app.core.hf_cache import find_local_snapshot

    snaps = tmp_path / "models--BAAI--bge-m3" / "snapshots"
    partial = snaps / "aaa_partial"          # interrupted download: weights only, no config.json
    complete = snaps / "bbb_complete"
    partial.mkdir(parents=True)
    complete.mkdir(parents=True)
    (partial / "model.safetensors").write_bytes(b"w")
    (complete / "config.json").write_text("{}")
    (complete / "pytorch_model.bin").write_bytes(b"w")
    os.utime(complete, (time.time() - 100, time.time() - 100))  # partial is *newer*, still must lose

    assert find_local_snapshot("BAAI/bge-m3", hub_dir=tmp_path) == str(complete)
    assert find_local_snapshot("BAAI/unknown-model", hub_dir=tmp_path) is None


def test_find_local_snapshot_returns_none_when_nothing_is_complete(tmp_path: Path):
    from app.core.hf_cache import find_local_snapshot

    only_config = tmp_path / "models--org--m" / "snapshots" / "x"
    only_config.mkdir(parents=True)
    (only_config / "config.json").write_text("{}")

    assert find_local_snapshot("org/m", hub_dir=tmp_path) is None


def test_default_paths_are_not_machine_specific():
    # the defaults declared in Settings, not the live values: .env or the Docker image may override them
    from app.core.config import Settings

    defaults = {name: field.default for name, field in Settings.model_fields.items()}
    project_root = Path(__file__).resolve().parents[1]
    assert Path(defaults["PADDLE_CACHE_DIR"]).is_relative_to(project_root)
    assert Path(defaults["PADDLE_HOME_DIR"]).is_relative_to(project_root)
    assert Path(defaults["BM25_STORAGE_PATH"]) == project_root / "data" / "bm25_index.json"
    assert Path(defaults["INDEX_JOB_STORE_PATH"]) == project_root / "data" / "index_jobs.sqlite3"
    assert defaults["LOCAL_SNAPSHOT_PATH"] is None


# ---------------------------------------------------------------------------
# Optional API-key authentication
# ---------------------------------------------------------------------------

# DELETE with a blank id returns 400 once authentication passes, without touching Qdrant or any model.
_AUTH_PROBE = ("delete", "/documents/%20")


def _probe(headers=None):
    method, url = _AUTH_PROBE
    return getattr(client, method)(url, headers=headers or {})


def test_api_is_open_when_no_api_key_is_configured(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", None)
    assert _probe().status_code == 400  # reached the handler


def test_empty_api_key_means_authentication_disabled(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "")
    assert _probe().status_code == 400


@pytest.mark.parametrize("headers", [None, {"X-API-Key": "wrong"}, {"X-API-Key": ""}])
def test_requests_without_valid_api_key_are_rejected(monkeypatch, headers):
    monkeypatch.setattr(settings, "API_KEY", "s3cret-key")
    res = _probe(headers)

    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "ApiKey"


def test_valid_api_key_is_accepted(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "s3cret-key")
    assert _probe({"X-API-Key": "s3cret-key"}).status_code == 400  # authenticated, then the handler's own 400


@pytest.mark.parametrize(
    "method,url",
    [
        ("post", "/documents/parse"),
        ("post", "/documents/index"),
        ("post", "/search/vector"),
        ("post", "/search/hybrid"),
        ("post", "/rag/query"),
        ("delete", "/documents/abc"),
    ],
)
def test_every_data_route_requires_the_key(monkeypatch, method, url):
    monkeypatch.setattr(settings, "API_KEY", "s3cret-key")
    assert getattr(client, method)(url).status_code == 401


def test_health_stays_public_when_api_key_is_set(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "s3cret-key")
    assert client.get("/health").status_code == 200


def test_cors_does_not_allow_credentials():
    res = client.options(
        "/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-credentials" not in res.headers


# ---------------------------------------------------------------------------
# Embedding model returns to the GPU after an out-of-memory CPU fallback
# ---------------------------------------------------------------------------

class _FakeEmbeddingModel:
    """Stands in for SentenceTransformer: records device moves, returns unit-norm 4-dim vectors."""

    def __init__(self, fail_cuda_moves: bool = False):
        self.moves = []
        self.fail_cuda_moves = fail_cuda_moves
        self.half_calls = 0

    def to(self, device):
        self.moves.append(device)
        if device == "cuda" and self.fail_cuda_moves:
            raise RuntimeError("CUDA out of memory")

    def half(self):
        self.half_calls += 1

    def float(self):
        pass

    def encode(self, texts, **kwargs):
        import numpy as np

        return np.full((len(texts), 4), 0.5, dtype="float32")


def _embedding_service(model, device, target):
    from app.services.embedding_service import EmbeddingService

    svc = EmbeddingService.__new__(EmbeddingService)
    svc.model, svc.device, svc._target_device = model, device, target
    svc.dimension = 4
    svc._last_gpu_restore_attempt = float("-inf")
    return svc


@pytest.fixture
def fake_cuda(monkeypatch):
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "empty_cache", lambda: None)


def test_cpu_fallback_hands_the_model_back_to_the_gpu(fake_cuda):
    model = _FakeEmbeddingModel()
    svc = _embedding_service(model, device="cuda", target="cuda")

    vectors = svc._cpu_fallback_embed(["a", "b"])

    assert len(vectors) == 2
    assert model.moves == ["cpu", "cuda"]
    assert model.half_calls == 1  # FP16 restored
    assert svc.device == "cuda"


def test_failed_gpu_restore_keeps_working_on_cpu(fake_cuda):
    model = _FakeEmbeddingModel(fail_cuda_moves=True)
    svc = _embedding_service(model, device="cuda", target="cuda")

    vectors = svc._cpu_fallback_embed(["a"])

    assert len(vectors) == 1  # the request still succeeds
    assert svc.device == "cpu"
    assert model.moves[-1] == "cpu"  # no weights left half on the GPU


def test_cpu_only_service_never_touches_the_gpu(fake_cuda):
    model = _FakeEmbeddingModel()
    svc = _embedding_service(model, device="cpu", target="cpu")

    svc._cpu_fallback_embed(["a"])

    assert "cuda" not in model.moves
    assert svc.device == "cpu"


def test_stranded_cpu_model_recovers_gpu_on_next_request_with_cooldown(fake_cuda):
    model = _FakeEmbeddingModel(fail_cuda_moves=True)
    svc = _embedding_service(model, device="cpu", target="cuda")

    svc._embed_with_retry(["a"], 2)  # first attempt fails -> stays on CPU, but the request is served
    svc._embed_with_retry(["b"], 2)  # within the cooldown: must NOT retry the 2 GB move
    assert model.moves.count("cuda") == 1
    assert svc.device == "cpu"

    model.fail_cuda_moves = False
    svc._last_gpu_restore_attempt = float("-inf")  # cooldown elapsed
    svc._embed_with_retry(["c"], 2)
    assert svc.device == "cuda"
