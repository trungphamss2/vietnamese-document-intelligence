"""LLM call and token usage tracking per RAG request (pre-Milestone 06 instrumentation)."""

import json
import threading
from typing import Any, Dict, List
from unittest.mock import MagicMock

import httpx

from app.schemas.chunk import HybridSearchResponse, HybridSearchResultItem
from app.schemas.rag import RAGQueryRequest
from app.services.agentic_rag_service import AgenticRAGService
from app.services.llm_service import OpenAICompatibleLLMClient, track_llm_usage

_ANSWER = json.dumps(
    {
        "answer": "Thời hạn hợp đồng là 12 tháng.",
        "cited_chunk_ids": ["c1"],
        "insufficient_evidence": False,
        "missing_query": None,
    }
)
_ROUTE = json.dumps({"route": "simple", "sub_queries": ["q"]})


def _completion(content: str, usage: Dict[str, int] | None) -> Dict[str, Any]:
    body: Dict[str, Any] = {"choices": [{"message": {"content": content}}]}
    if usage is not None:
        body["usage"] = usage
    return body


def _client(responses: List[Dict[str, Any]]) -> OpenAICompatibleLLMClient:
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=queue.pop(0))

    return OpenAICompatibleLLMClient(
        base_url="http://localhost:8000/v1",
        api_key="",
        model="usage-test-model",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def _hybrid_mock() -> MagicMock:
    mock = MagicMock()
    mock.search_hybrid.return_value = HybridSearchResponse(
        query="q",
        total_results=1,
        results=[
            HybridSearchResultItem(
                chunk_id="c1",
                document_id="d1",
                filename="hop_dong.pdf",
                page=1,
                content_type="paragraph",
                text="Điều 2: Thời hạn hợp đồng là 12 tháng.",
                score=0.9,
                rrf_score=0.03,
                rerank_score=0.9,
            )
        ],
        dense_candidates_count=1,
        sparse_candidates_count=1,
        fused_candidates_count=1,
        rerank_applied=True,
        search_time_ms=1.0,
    )
    return mock


def test_client_adds_reported_token_usage_to_active_tracker():
    client = _client(
        [
            _completion("a", {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}),
            _completion("b", {"prompt_tokens": 50, "completion_tokens": 5, "total_tokens": 55}),
        ]
    )
    with track_llm_usage() as usage:
        client.chat_completion([{"role": "user", "content": "x"}])
        client.chat_completion([{"role": "user", "content": "y"}])

    assert (usage.prompt_tokens, usage.completion_tokens, usage.total_tokens) == (150, 25, 175)
    assert usage.usage_reports == 2


def test_missing_usage_block_is_not_counted_as_zero_tokens():
    client = _client([_completion("a", None)])
    with track_llm_usage() as usage:
        client.chat_completion([{"role": "user", "content": "x"}])

    assert usage.usage_reports == 0
    assert usage.as_metadata()["total_tokens"] is None


def test_client_works_without_an_active_tracker():
    client = _client([_completion("ok", {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2})])
    assert client.chat_completion([{"role": "user", "content": "x"}]) == "ok"


def test_rag_metadata_reports_llm_calls_and_tokens():
    llm = _client(
        [
            _completion(_ROUTE, {"prompt_tokens": 80, "completion_tokens": 10, "total_tokens": 90}),
            _completion(_ANSWER, {"prompt_tokens": 400, "completion_tokens": 30, "total_tokens": 430}),
        ]
    )
    service = AgenticRAGService(llm_client=llm, hybrid_search_service=_hybrid_mock())

    res = service.answer_query(RAGQueryRequest(query="Thời hạn hợp đồng?"))

    assert res.status == "answered"
    assert res.metadata.llm_calls == 2
    assert res.metadata.prompt_tokens == 480
    assert res.metadata.completion_tokens == 40
    assert res.metadata.total_tokens == 520


def test_answer_query_with_evidence_returns_full_retrieved_chunks():
    llm = _client([_completion(_ROUTE, None), _completion(_ANSWER, None)])
    service = AgenticRAGService(llm_client=llm, hybrid_search_service=_hybrid_mock())

    res, evidence = service.answer_query_with_evidence(RAGQueryRequest(query="Thời hạn hợp đồng?"))

    assert res.status == "answered"
    assert [c["chunk_id"] for c in evidence] == ["c1"]
    assert evidence[0]["text"] == "Điều 2: Thời hạn hợp đồng là 12 tháng."


def test_rag_metadata_counts_calls_for_clients_without_usage():
    """Any BaseLLMClient (e.g. a mock) is counted; tokens stay None when nothing was reported."""

    class _NoUsageClient:
        model = "no-usage"

        def __init__(self) -> None:
            self.responses = [_ROUTE, _ANSWER]

        def chat_completion(self, messages, temperature=None, max_tokens=None, response_format_json=False):
            return self.responses.pop(0)

    service = AgenticRAGService(llm_client=_NoUsageClient(), hybrid_search_service=_hybrid_mock())
    res = service.answer_query(RAGQueryRequest(query="Thời hạn hợp đồng?"))

    assert res.metadata.llm_calls == 2
    assert res.metadata.total_tokens is None
    assert res.metadata.model == "no-usage"


def test_usage_trackers_are_isolated_between_concurrent_requests():
    """The LLM client is a shared singleton; each request thread must only see its own usage."""
    results: Dict[str, int] = {}
    barrier = threading.Barrier(2)

    def worker(name: str, tokens: int) -> None:
        client = _client(
            [_completion("x", {"prompt_tokens": tokens, "completion_tokens": 0, "total_tokens": tokens})] * 3
        )
        with track_llm_usage() as usage:
            for _ in range(3):
                barrier.wait()
                client.chat_completion([{"role": "user", "content": name}])
        results[name] = usage.total_tokens

    threads = [threading.Thread(target=worker, args=("a", 10)), threading.Thread(target=worker, args=("b", 1000))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results == {"a": 30, "b": 3000}


# --- rate limiting (HTTP 429) --------------------------------------------------------------------

import pytest  # noqa: E402

from app.core.exceptions import LLMRateLimitError  # noqa: E402
from app.services import llm_service  # noqa: E402

_DAILY_QUOTA_BODY = {
    "error": {"code": 429, "message": "Rate limit exceeded: free-models-per-day. Add credits to unlock more."}
}


def _scripted_client(responses, max_retries=2):
    queue = list(responses)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return queue.pop(0)

    client = OpenAICompatibleLLMClient(
        base_url="https://openrouter.ai/api/v1",
        api_key="sk-test",
        model="m:free",
        max_retries=max_retries,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    return client, calls


@pytest.fixture
def sleeps(monkeypatch):
    recorded = []
    monkeypatch.setattr(llm_service.time, "sleep", lambda s: recorded.append(s))
    return recorded


def test_daily_quota_429_stops_immediately_without_retrying(sleeps):
    client, calls = _scripted_client([httpx.Response(429, json=_DAILY_QUOTA_BODY)] * 3)

    with pytest.raises(LLMRateLimitError) as exc:
        client.chat_completion([{"role": "user", "content": "x"}])

    assert exc.value.quota_exhausted is True
    assert "free-models-per-day" in str(exc.value)
    assert calls["n"] == 1
    assert sleeps == []


def test_transient_429_waits_for_retry_after_then_succeeds(sleeps):
    client, calls = _scripted_client(
        [
            httpx.Response(429, headers={"Retry-After": "7"}, json={"error": {"message": "Rate limit exceeded"}}),
            httpx.Response(200, json=_completion("ok", None)),
        ]
    )

    assert client.chat_completion([{"role": "user", "content": "x"}]) == "ok"
    assert calls["n"] == 2
    assert sleeps == [7.0]


def test_persistent_429_raises_rate_limit_error_with_provider_message(sleeps):
    body = {"error": {"message": "Rate limit exceeded: free-models-per-min"}}
    client, calls = _scripted_client([httpx.Response(429, json=body)] * 3, max_retries=2)

    with pytest.raises(LLMRateLimitError) as exc:
        client.chat_completion([{"role": "user", "content": "x"}])

    assert exc.value.quota_exhausted is False
    assert "free-models-per-min" in str(exc.value)
    assert calls["n"] == 3
    assert len(sleeps) == 2 and all(5 <= s <= 30 for s in sleeps)


def test_http_errors_include_the_provider_error_message(sleeps):
    client, _ = _scripted_client([httpx.Response(404, json={"error": {"message": "No endpoints found for m:free"}})])

    with pytest.raises(llm_service.LLMClientError, match="No endpoints found"):
        client.chat_completion([{"role": "user", "content": "x"}])


def test_empty_content_error_explains_token_limit_reached_while_reasoning(sleeps):
    body = {"choices": [{"message": {"content": None, "reasoning": "long thoughts"}, "finish_reason": "length"}]}
    client, _ = _scripted_client([httpx.Response(200, json=body)])

    with pytest.raises(llm_service.LLMClientError, match="finish_reason=length.*reasoning.*LLM_MAX_TOKENS"):
        client.chat_completion([{"role": "user", "content": "x"}])
