"""Streamed Agentic RAG: progress events, answer tokens and POST /rag/query/stream (Server-Sent Events).

No real LLM: scripted clients and httpx.MockTransport only (CLAUDE.md rule 3).
"""

import json
from typing import Any, Dict, Iterator, List, Optional
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.exceptions import LLMClientError, LLMRateLimitError, LLMTimeoutError
from app.main import app
from app.schemas.chunk import HybridSearchResponse, HybridSearchResultItem
from app.schemas.rag import RAGQueryRequest
from app.services.agentic_rag_service import AgenticRAGService, get_agentic_rag_service
from app.services.llm_service import (
    AnswerFieldExtractor,
    OpenAICompatibleLLMClient,
    UsageCountingLLMClient,
    track_llm_usage,
)

client = TestClient(app)

QUESTION = "Thời hạn hợp đồng CNTT là bao lâu?"
ANSWER = 'Thời hạn là 12 tháng "kể từ ngày ký".\n- Gia hạn: 6 tháng.'
CHUNK = HybridSearchResultItem(
    chunk_id="c_hd_01",
    document_id="doc_hd_01",
    filename="hop_dong_cntt.pdf",
    page=1,
    content_type="paragraph",
    text="Điều 2: Thời hạn thực hiện hợp đồng là 12 tháng kể từ ngày ký, gia hạn 6 tháng.",
    score=0.91,
    rrf_score=0.032,
    rerank_score=0.91,
)


def _hybrid(items: List[HybridSearchResultItem]) -> MagicMock:
    mock = MagicMock()
    mock.search_hybrid.return_value = HybridSearchResponse(
        query=QUESTION,
        total_results=len(items),
        results=items,
        dense_candidates_count=len(items),
        sparse_candidates_count=len(items),
        fused_candidates_count=len(items),
        rerank_applied=True,
        search_time_ms=5.0,
    )
    return mock


def _router(route: str = "simple") -> str:
    return json.dumps({"route": route, "sub_queries": [QUESTION]})


def _generation(answer: str = ANSWER, cited: Optional[List[str]] = None) -> str:
    return json.dumps(
        {"answer": answer, "cited_chunk_ids": ["c_hd_01"] if cited is None else cited,
         "insufficient_evidence": False, "missing_query": None},
        ensure_ascii=False,
    )


def _pieces(text: str, size: int = 7) -> List[str]:
    return [text[i : i + size] for i in range(0, len(text), size)]


class StreamingScriptedLLM:
    """Router answers come from chat_completion; generations are streamed in small pieces."""

    def __init__(self, completions: List[str], streams: List[Any]) -> None:
        self.model = "mock-streaming-llm"
        self.completions = list(completions)
        self.streams = list(streams)  # each: the full text to stream, or an exception to raise first
        self.calls: List[str] = []

    def chat_completion(self, messages, temperature=None, max_tokens=None, response_format_json=False) -> str:
        self.calls.append("complete")
        return self.completions.pop(0)

    def chat_completion_stream(self, messages, temperature=None, max_tokens=None, response_format_json=False) -> Iterator[str]:
        self.calls.append("stream")
        item = self.streams.pop(0)
        if isinstance(item, Exception):
            raise item
        yield from _pieces(item)


def _run(llm, items=None, **request) -> tuple:
    events: List[tuple] = []
    service = AgenticRAGService(llm_client=llm, hybrid_search_service=_hybrid(items if items is not None else [CHUNK]))
    response = service.answer_query(RAGQueryRequest(query=QUESTION, **request), on_event=lambda e, d: events.append((e, d)))
    return response, events


def _deltas(events) -> str:
    return "".join(d["text"] for e, d in events if e == "answer_delta")


# ---------- partial JSON: the "answer" field while the generation is still arriving ----------

def test_answer_extractor_decodes_the_answer_field_piece_by_piece():
    raw = json.dumps({"cited_chunk_ids": ["c1"], "answer": 'Giá "trọn gói"\nlà 850.000 ₫ \\ năm', "x": "y"}, ensure_ascii=True)
    extractor = AnswerFieldExtractor()

    out = "".join(extractor.feed(ch) for ch in raw)  # one character at a time: escapes and \\uXXXX split

    assert out == 'Giá "trọn gói"\nlà 850.000 ₫ \\ năm'
    assert extractor.feed('"ignored after the closing quote"') == ""


def test_answer_extractor_finds_the_field_inside_a_markdown_fence_and_ignores_other_keys():
    extractor = AnswerFieldExtractor()
    chunks = ['```json\n{"insufficient_evidence": false, "ans', 'wer"  :  "Xin ', 'chào"}\n```']

    assert [extractor.feed(c) for c in chunks] == ["", "Xin ", "chào"]


def test_answer_extractor_returns_nothing_without_an_answer_field():
    extractor = AnswerFieldExtractor()

    assert extractor.feed('{"route": "simple", "sub_queries": ["a"]}') == ""


# ---------- the HTTP client: OpenAI-compatible streaming ----------

def _sse_body(pieces: List[str], usage: Optional[Dict[str, int]] = None) -> bytes:
    lines = [": OPENROUTER PROCESSING", ""]
    for piece in pieces:
        lines += ["data: " + json.dumps({"choices": [{"delta": {"content": piece}}]}), ""]
    lines += ["data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": usage}), ""]
    lines += ["data: [DONE]", ""]
    return "\n".join(lines).encode("utf-8")


def test_stream_completion_yields_content_and_records_usage():
    seen: Dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["payload"] = json.loads(request.content)
        body = _sse_body(_pieces(_generation()), {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150})
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    llm = UsageCountingLLMClient(OpenAICompatibleLLMClient(
        base_url="http://localhost:9/v1", api_key="test", model="m", http_client=httpx.Client(transport=httpx.MockTransport(handler))))
    with track_llm_usage() as usage:
        text = "".join(llm.chat_completion_stream(messages=[{"role": "user", "content": "x"}], response_format_json=True))

    assert text == _generation()
    assert seen["payload"]["stream"] is True and seen["payload"]["response_format"] == {"type": "json_object"}
    assert usage.llm_calls == 1 and usage.total_tokens == 150


@pytest.mark.parametrize(
    "status, body, error",
    [
        (400, {"error": {"message": "stream not supported"}}, LLMClientError),
        (429, {"error": {"message": "Rate limit exceeded: free-models-per-day"}}, LLMRateLimitError),
    ],
)
def test_stream_completion_reports_provider_errors(status, body, error):
    llm = OpenAICompatibleLLMClient(
        base_url="http://localhost:9/v1", api_key="test", model="m",
        http_client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status, json=body))))

    with pytest.raises(error):
        list(llm.chat_completion_stream(messages=[{"role": "user", "content": "x"}]))


# ---------- progress events from the LangGraph workflow ----------

def test_service_reports_each_step_and_streams_the_answer_text():
    llm = StreamingScriptedLLM([_router()], [_generation()])

    response, events = _run(llm)

    kinds = [e for e, _ in events if e != "answer_delta"]
    assert kinds == ["route", "retrieve", "evidence", "generate", "validate"]
    data = dict((e, d) for e, d in events if e != "answer_delta")
    assert data["route"] == {"route": "simple", "sub_queries": [QUESTION]}
    assert data["retrieve"]["queries"] == [{"query": QUESTION, "chunks": 1}]
    assert data["evidence"]["chunks"] == 1 and data["evidence"]["documents"] == ["hop_dong_cntt.pdf"]
    assert data["validate"]["outcome"] == "ok"
    # the streamed text is exactly the final answer, and arrived in several pieces
    assert _deltas(events) == response.answer == ANSWER
    assert sum(1 for e, _ in events if e == "answer_delta") > 3
    assert llm.calls == ["complete", "stream"]


def test_regenerated_answer_is_announced_so_the_reader_can_discard_the_first_text():
    llm = StreamingScriptedLLM([_router()], [_generation("Câu trả lời sai", cited=["khong_ton_tai"]), _generation()])

    response, events = _run(llm)

    kinds = [e for e, _ in events if e != "answer_delta"]
    assert kinds == ["route", "retrieve", "evidence", "generate", "validate", "generate", "validate"]
    validations = [d for e, d in events if e == "validate"]
    assert validations[0]["outcome"] == "retry_citations" and validations[1]["outcome"] == "ok"
    second = events.index(("generate", {}), events.index(("validate", validations[0])))
    assert _deltas(events[second:]) == response.answer == ANSWER


def test_generation_falls_back_to_a_plain_call_when_the_provider_cannot_stream():
    llm = StreamingScriptedLLM([_router(), _generation()], [LLMClientError("HTTP 400: stream not supported")])

    response, events = _run(llm)

    assert response.status == "answered" and response.answer == ANSWER
    assert llm.calls == ["complete", "stream", "complete"]
    assert _deltas(events) == ""


def test_a_daily_quota_error_is_not_retried_without_streaming():
    llm = StreamingScriptedLLM([_router()], [LLMRateLimitError("free-models-per-day", quota_exhausted=True)])

    with pytest.raises(LLMRateLimitError):
        _run(llm)
    assert llm.calls == ["complete", "stream"]


def test_answer_tokens_are_not_streamed_when_the_setting_is_off(monkeypatch):
    monkeypatch.setattr(settings, "RAG_STREAM_ANSWER_TOKENS", False)
    llm = StreamingScriptedLLM([_router(), _generation()], [])

    response, events = _run(llm)

    assert llm.calls == ["complete", "complete"]
    assert _deltas(events) == "" and [e for e, _ in events][-1] == "validate"
    assert response.answer == ANSWER


def test_no_evidence_reports_the_empty_retrieval_and_skips_generation():
    llm = StreamingScriptedLLM([_router()], [])

    response, events = _run(llm, items=[])

    assert [e for e, _ in events] == ["route", "retrieve", "evidence"]
    assert dict(events)["evidence"]["chunks"] == 0
    assert response.insufficient_evidence is True


def test_blocking_query_path_is_unchanged_by_the_reporting():
    """answer_query without on_event behaves as before: no streaming call is made."""
    llm = StreamingScriptedLLM([_router(), _generation()], [])
    service = AgenticRAGService(llm_client=llm, hybrid_search_service=_hybrid([CHUNK]))

    response = service.answer_query(RAGQueryRequest(query=QUESTION))

    assert response.answer == ANSWER and llm.calls == ["complete", "complete"]


# ---------- POST /rag/query/stream ----------

def _read_sse(text: str) -> List[tuple]:
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        name, data = None, []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
        if name:
            events.append((name, json.loads("\n".join(data))))
    return events


def _post_stream(service, payload=None, headers=None):
    app.dependency_overrides[get_agentic_rag_service] = lambda: service
    try:
        return client.post("/rag/query/stream", json=payload or {"query": QUESTION}, headers=headers or {})
    finally:
        app.dependency_overrides.pop(get_agentic_rag_service, None)


def test_stream_endpoint_sends_progress_then_the_same_result_as_rag_query():
    service = AgenticRAGService(llm_client=StreamingScriptedLLM([_router()], [_generation()]), hybrid_search_service=_hybrid([CHUNK]))

    res = _post_stream(service, {"query": QUESTION, "document_id": "doc_hd_01"})

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    assert res.headers["cache-control"] == "no-cache"
    events = _read_sse(res.text)
    names = [e for e, _ in events]
    assert names[0] == "start" and names[-1] == "result"
    assert {"route", "retrieve", "evidence", "generate", "answer_delta", "validate"} <= set(names)
    result = events[-1][1]
    assert result["status"] == "answered" and result["answer"] == ANSWER
    assert result["citations"][0]["chunk_id"] == "c_hd_01"
    assert "".join(d["text"] for e, d in events if e == "answer_delta") == ANSWER


@pytest.mark.parametrize(
    "error, status",
    [(LLMTimeoutError("timed out"), 504), (LLMClientError("provider down"), 502),
     (LLMRateLimitError("free-models-per-day", quota_exhausted=True), 502)],
)
def test_stream_endpoint_reports_failures_as_an_error_event(error, status):
    service = MagicMock()
    service.answer_query.side_effect = error

    res = _post_stream(service)

    assert res.status_code == 200  # the stream had started; the failure is the last event
    events = _read_sse(res.text)
    assert events[-1][0] == "error"
    assert events[-1][1]["status_code"] == status and events[-1][1]["detail"]


def test_stream_endpoint_validates_before_streaming():
    assert client.post("/rag/query/stream", json={"query": "   "}).status_code == 400
    assert client.post("/rag/query/stream", json={"query": ""}).status_code == 422


def test_stream_endpoint_is_off_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "RAG_STREAMING_ENABLED", False)

    assert client.post("/rag/query/stream", json={"query": QUESTION}).status_code == 404


def test_stream_endpoint_requires_the_api_key(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "secret-key")

    assert client.post("/rag/query/stream", json={"query": QUESTION}).status_code == 401
