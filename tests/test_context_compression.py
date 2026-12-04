"""Tests for reranker-based contextual compression of RAG evidence (Milestone 06). No GPU, no LLM."""

import json
from typing import List
from unittest.mock import MagicMock

from app.core.config import Settings, settings
from app.schemas.chunk import HybridSearchResponse, HybridSearchResultItem
from app.schemas.rag import RAGQueryRequest
from app.services.agentic_rag_service import AgenticRAGService
from app.services.context_compressor import ContextCompressor

TABLE_CHUNK = (
    "Bảng (Dữ liệu):\n"
    "| Cấp bậc | Chức danh | Lương cơ bản (VND) |\n"
    "| --- | --- | --- |\n"
    "| Level 1 | Junior AI Engineer | 18.000.000 - 25.000.000 |\n"
    "| Level 2 | RAG Engineer | 26.000.000 - 38.000.000 |\n"
    "| Level 3 | Senior AI Engineer | 40.000.000 - 60.000.000 |\n"
    "| Level 4 | AI Lead | 65.000.000 - 90.000.000 |"
)

PROSE_CHUNK = (
    "Điều 1. Phạm vi áp dụng cho toàn bộ nhân sự chính thức của công ty trong năm tài chính 2026. "
    "Điều 2. Nhân viên khối kỹ thuật được làm việc từ xa tối đa 02 ngày mỗi tuần. "
    "Điều 3. Trang phục công sở được quy định riêng theo từng phòng ban và mùa trong năm. "
    "Điều 4. Chế độ nghỉ phép năm là 12 ngày, cộng thêm 1 ngày cho mỗi 5 năm công tác."
)


class KeywordScorer:
    """Stands in for the cross-encoder: a unit scores high only when it contains one of the keywords."""

    def __init__(self, *keywords: str) -> None:
        self.keywords = [k.lower() for k in keywords]
        self.pairs: List[tuple] = []

    def __call__(self, pairs):
        self.pairs.extend(pairs)
        return [0.9 if any(k in text.lower() for k in self.keywords) else 0.001 for _, text in pairs]


def _compressor(scorer, **overrides) -> ContextCompressor:
    options = {"threshold": 0.02, "min_keep_units": 1, "min_chunk_chars": 100}
    options.update(overrides)
    return ContextCompressor(scorer=scorer, **options)


def test_table_chunk_keeps_title_header_and_only_relevant_rows():
    compressed = _compressor(KeywordScorer("senior")).compress(["Lương Senior AI Engineer?"], TABLE_CHUNK)

    lines = compressed.split("\n")
    assert lines[:3] == TABLE_CHUNK.split("\n")[:3]
    assert lines[3:] == ["| Level 3 | Senior AI Engineer | 40.000.000 - 60.000.000 |"]


def test_prose_chunk_drops_irrelevant_sentences_and_keeps_order():
    compressed = _compressor(KeywordScorer("từ xa", "nghỉ phép")).compress(["câu hỏi"], PROSE_CHUNK)

    assert "Điều 2" in compressed and "Điều 4" in compressed
    assert "Điều 1" not in compressed and "Điều 3" not in compressed
    assert compressed.index("Điều 2") < compressed.index("Điều 4")


def test_keeps_best_units_even_when_all_score_below_threshold():
    scores = {"Điều 1": 0.004, "Điều 2": 0.010, "Điều 3": 0.001, "Điều 4": 0.008}

    def scorer(pairs):
        return [next(v for k, v in scores.items() if text.startswith(k)) for _, text in pairs]

    compressed = _compressor(scorer, min_keep_units=2).compress(["q"], PROSE_CHUNK)

    assert "Điều 2" in compressed and "Điều 4" in compressed
    assert "Điều 1" not in compressed and "Điều 3" not in compressed


def test_unit_relevant_to_any_query_is_kept():
    """Multi-hop: a chunk retrieved for one sub-query must keep what that sub-query needs."""
    scorer = KeywordScorer("nghỉ phép")
    compressed = _compressor(scorer).compress(["làm việc từ xa", "số ngày nghỉ phép"], PROSE_CHUNK)

    assert "Điều 4" in compressed
    assert {q for q, _ in scorer.pairs} == {"làm việc từ xa", "số ngày nghỉ phép"}


def test_short_chunk_is_returned_unchanged_without_scoring():
    scorer = KeywordScorer("x")
    text = "Điều 2. Thời hạn hợp đồng là 12 tháng."

    assert _compressor(scorer, min_chunk_chars=200).compress(["q"], text) == text
    assert scorer.pairs == []


def test_scorer_failure_falls_back_to_full_text():
    def broken(pairs):
        raise RuntimeError("CUDA error")

    assert _compressor(broken).compress(["q"], PROSE_CHUNK) == PROSE_CHUNK


# --- integration with the LangGraph workflow ----------------------------------------------------


class _ScriptedLLM:
    def __init__(self, responses: List[str]) -> None:
        self.responses, self.calls = list(responses), []
        self.model = "mock"

    def chat_completion(self, messages, temperature=0.0, max_tokens=1024, response_format_json=False) -> str:
        self.calls.append(messages)
        return self.responses.pop(0)


def _service(compressor, chunk_text: str):
    hybrid = MagicMock()
    item = HybridSearchResultItem(
        chunk_id="c1", document_id="d1", filename="quy_che.docx", page=1, content_type="paragraph",
        text=chunk_text, score=0.9, rrf_score=0.03, rerank_score=0.9,
    )
    hybrid.search_hybrid.return_value = HybridSearchResponse(
        query="q", total_results=1, results=[item], dense_candidates_count=1, sparse_candidates_count=1,
        fused_candidates_count=1, rerank_applied=True, search_time_ms=1.0,
    )
    llm = _ScriptedLLM(
        [
            json.dumps({"route": "simple", "sub_queries": ["x"]}),
            json.dumps({"answer": "Tối đa 02 ngày.", "cited_chunk_ids": ["c1"], "insufficient_evidence": False}),
        ]
    )
    return AgenticRAGService(llm_client=llm, hybrid_search_service=hybrid, context_compressor=compressor), llm


def _generation_prompt(llm: _ScriptedLLM) -> str:
    return llm.calls[1][1]["content"]


def test_generation_prompt_uses_compressed_evidence_but_citation_keeps_original_text():
    service, llm = _service(_compressor(KeywordScorer("từ xa")), PROSE_CHUNK)

    response, evidence = service.answer_query_with_evidence(RAGQueryRequest(query="Làm việc từ xa mấy ngày?"))

    prompt = _generation_prompt(llm)
    assert "Điều 2" in prompt
    assert "Điều 3" not in prompt
    assert response.citations[0].excerpt.startswith("Điều 1.")
    assert evidence[0]["text"] == PROSE_CHUNK


def test_compression_is_off_by_default_and_prompt_gets_full_chunk(monkeypatch):
    assert Settings.model_fields["RAG_ENABLE_CONTEXT_COMPRESSION"].default is False
    monkeypatch.setattr(settings, "RAG_ENABLE_CONTEXT_COMPRESSION", False)
    service, llm = _service(None, PROSE_CHUNK)

    service.answer_query(RAGQueryRequest(query="Làm việc từ xa mấy ngày?"))

    assert PROSE_CHUNK in _generation_prompt(llm)


def test_metadata_reports_evidence_size_before_and_after_compression():
    service, _ = _service(_compressor(KeywordScorer("từ xa")), PROSE_CHUNK)

    response = service.answer_query(RAGQueryRequest(query="Làm việc từ xa mấy ngày?"))

    assert response.metadata.evidence_chars == len(PROSE_CHUNK)
    assert 0 < response.metadata.compressed_evidence_chars < len(PROSE_CHUNK)


PDF_LINES_CHUNK = (
    "II. KẾT QUẢ TÀI CHÍNH TỔNG HỢP QUÝ 3 NĂM 2026. Đơn vị tính: triệu đồng, số liệu chưa kiểm toán.\n"
    "Chỉ tiêu tài chính\nQuý 2/2026\nQuý 3/2026\n"
    "6. Lợi nhuận trước thuế (EBT)\n7.100\n13.330\n"
    "7. Lợi nhuận sau thuế (NPAT)\n5.680\n10.664\n"
    "Nhận xét kết quả kinh doanh: mảng AI tiếp tục là động lực tăng trưởng chính của công ty."
)


def test_pdf_line_breaks_do_not_split_a_label_from_its_values():
    """PDF text breaks lines inside sentences and table cells; only sentence punctuation may split units."""
    compressed = _compressor(KeywordScorer("npat")).compress(["Lợi nhuận sau thuế?"], PDF_LINES_CHUNK)

    assert "7. Lợi nhuận sau thuế (NPAT)\n5.680\n10.664" in compressed


def test_list_number_stays_with_its_item():
    text = (
        "Chính sách làm việc áp dụng cho toàn bộ nhân viên chính thức trong năm. "
        "Quy định cụ thể như sau: 1. Nhân viên được làm việc từ xa tối đa 02 ngày mỗi tuần. "
        "2. Trang phục công sở được quy định riêng theo từng phòng ban và mùa trong năm."
    )
    compressed = _compressor(KeywordScorer("từ xa")).compress(["từ xa"], text)

    assert "1. Nhân viên được làm việc từ xa" in compressed
    assert "Trang phục" not in compressed


def test_factory_follows_settings_without_loading_the_reranker(monkeypatch):
    from app.services import context_compressor

    monkeypatch.setattr(settings, "RAG_ENABLE_CONTEXT_COMPRESSION", False)
    assert context_compressor.get_context_compressor() is None

    monkeypatch.setattr(settings, "RAG_ENABLE_CONTEXT_COMPRESSION", True)
    monkeypatch.setattr(settings, "RAG_COMPRESSION_THRESHOLD", 0.3)
    monkeypatch.setattr(settings, "RAG_COMPRESSION_MIN_KEEP_UNITS", 3)
    monkeypatch.setattr(settings, "RAG_COMPRESSION_MIN_CHUNK_CHARS", 150)
    built = context_compressor.get_context_compressor()
    assert (built.threshold, built.min_keep_units, built.min_chunk_chars) == (0.3, 3, 150)
