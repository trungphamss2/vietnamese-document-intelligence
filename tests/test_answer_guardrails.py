"""Tests for the numeric grounding guardrail (Milestone 06). Deterministic: no LLM, no GPU."""

import json
from typing import List
from unittest.mock import MagicMock

from app.core.config import Settings, settings
from app.schemas.chunk import HybridSearchResponse, HybridSearchResultItem
from app.schemas.rag import RAGQueryRequest
from app.services.agentic_rag_service import AgenticRAGService
from app.services.answer_guardrails import find_unsupported_numbers


def test_numbers_copied_from_evidence_are_supported():
    evidence = ["3.1 Tổng giá trị hợp đồng: 850.000.000 VNĐ (đã bao gồm thuế GTGT 10%)."]

    assert find_unsupported_numbers("Tổng giá trị là 850.000.000 VNĐ, đã gồm VAT 10%.", evidence) == []


def test_fabricated_number_is_reported_as_written_in_the_answer():
    evidence = ["Nhân viên khối kỹ thuật được làm việc từ xa tối đa 02 ngày mỗi tuần."]

    assert find_unsupported_numbers("Được làm việc từ xa tối đa 03 ngày mỗi tuần.", evidence) == ["03"]


def test_unit_words_and_separator_styles_match_the_same_value():
    evidence = ["Đơn vị tính: triệu VND. Doanh thu thuần: 42.500 58.200", "Ngân sách DA-05: 1.200.000.000 VND"]

    assert find_unsupported_numbers("Doanh thu đạt 58.200 triệu VND.", evidence) == []
    assert find_unsupported_numbers("Ngân sách DA-05 là 1,2 tỷ đồng.", evidence) == []


def test_sums_and_differences_of_evidence_numbers_are_supported():
    """Comparison questions legitimately state computed differences (85 - 35 = 50 triệu; 94.2 - 78.5)."""
    evidence = ["Gói Enterprise: 85.000.000 VND/tháng", "GPU Inference Server: 35.000.000 VND/tháng"]
    assert find_unsupported_numbers("Gói Enterprise cao hơn 50.000.000 VND mỗi tháng.", evidence) == []

    recall = ["Hybrid Search đạt Recall@5 94.2%, vector search đạt 78.5%."]
    assert find_unsupported_numbers("Recall@5 tăng khoảng 15.7 điểm phần trăm.", recall) == []


def test_small_integers_must_appear_literally_not_as_arithmetic():
    """Otherwise almost any small number would be 'supported' by some difference of two evidence numbers."""
    evidence = ["Nghỉ phép 5 ngày, làm việc từ xa 2 ngày."]

    assert find_unsupported_numbers("Được nghỉ 3 ngày.", evidence) == ["3"]


def test_large_number_shifted_by_a_small_evidence_number_is_not_accepted_as_arithmetic():
    """40.000.001 must not pass as 40.000.000 + 1 just because "Level 1" appears in the evidence."""
    evidence = ["| Level 1 | Junior | 18.000.000 |", "| Level 3 | Senior AI Engineer | 40.000.000 - 60.000.000 |"]

    assert find_unsupported_numbers("Lương Senior: 40.000.001 - 60.000.000 VND.", evidence) == ["40.000.001"]
    assert find_unsupported_numbers("Mục tiêu năm 2027.", ["Kế hoạch năm 2026, quý 1."]) == ["2027"]


def test_dates_in_different_formats_are_supported():
    evidence = ["Nghỉ phép năm từ ngày 28/04/2026, có hiệu lực từ ngày 01 tháng 01 năm 2026."]

    assert find_unsupported_numbers("Bắt đầu 28 tháng 4 năm 2026; hiệu lực 01/01/2026.", evidence) == []


def test_numbers_from_the_question_and_list_markers_are_ignored():
    evidence = ["Doanh thu quý 3: 58.200 triệu VND."]
    answer = "1. Doanh thu quý 3/2026 là 58.200 triệu VND.\n2. Nguồn: báo cáo tài chính."

    assert find_unsupported_numbers(answer, evidence, question="Doanh thu quý 3/2026?") == []


# --- integration with the LangGraph workflow ----------------------------------------------------

EVIDENCE_TEXT = "Điều 5. Nhân viên khối kỹ thuật được làm việc từ xa tối đa 02 ngày mỗi tuần."


class _ScriptedLLM:
    def __init__(self, responses: List[str]) -> None:
        self.responses, self.calls = list(responses), []
        self.model = "mock"

    def chat_completion(self, messages, temperature=0.0, max_tokens=1024, response_format_json=False) -> str:
        self.calls.append(messages)
        return self.responses.pop(0)


def _answer(text: str) -> str:
    return json.dumps({"answer": text, "cited_chunk_ids": ["c1"], "insufficient_evidence": False})


def _run(monkeypatch, enabled: bool, *answers: str):
    monkeypatch.setattr(settings, "RAG_ENABLE_NUMERIC_GUARDRAIL", enabled)
    hybrid = MagicMock()
    item = HybridSearchResultItem(
        chunk_id="c1", document_id="d1", filename="quy_che.docx", page=1, content_type="paragraph",
        text=EVIDENCE_TEXT, score=0.9, rrf_score=0.03, rerank_score=0.9,
    )
    hybrid.search_hybrid.return_value = HybridSearchResponse(
        query="q", total_results=1, results=[item], dense_candidates_count=1, sparse_candidates_count=1,
        fused_candidates_count=1, rerank_applied=True, search_time_ms=1.0,
    )
    llm = _ScriptedLLM([json.dumps({"route": "simple", "sub_queries": ["x"]}), *answers])
    service = AgenticRAGService(llm_client=llm, hybrid_search_service=hybrid)
    return service.answer_query(RAGQueryRequest(query="Làm việc từ xa tối đa mấy ngày?")), llm


def test_unsupported_number_triggers_one_regeneration_with_feedback(monkeypatch):
    response, llm = _run(monkeypatch, True, _answer("Tối đa 03 ngày mỗi tuần."), _answer("Tối đa 02 ngày mỗi tuần."))

    retry_prompt = llm.calls[2][1]["content"]
    assert "03" in retry_prompt.split("Lưu ý sửa lỗi")[1]
    assert response.answer == "Tối đa 02 ngày mỗi tuần."
    assert response.metadata.unsupported_numbers == []
    assert response.metadata.validation_passed is True


def test_number_still_unsupported_after_retry_is_flagged_not_hidden(monkeypatch):
    response, llm = _run(monkeypatch, True, _answer("Tối đa 03 ngày."), _answer("Tối đa 03 ngày mỗi tuần."))

    assert len(llm.calls) == 3  # router + generation + exactly one retry
    assert response.status == "answered"
    assert response.metadata.unsupported_numbers == ["03"]
    assert response.metadata.validation_passed is False


def test_guardrail_is_off_by_default(monkeypatch):
    assert Settings.model_fields["RAG_ENABLE_NUMERIC_GUARDRAIL"].default is False
    response, llm = _run(monkeypatch, False, _answer("Tối đa 03 ngày mỗi tuần."))

    assert len(llm.calls) == 2
    assert response.metadata.unsupported_numbers is None
