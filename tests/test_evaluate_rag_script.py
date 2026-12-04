"""Offline tests for scripts/evaluate_rag.py and the optional RAGAS adapter (no LLM or network calls)."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.exceptions import LLMClientError
from app.evaluation.rag_eval import RAGEvalItem, aggregate_results
from app.services.llm_service import OpenAICompatibleLLMClient

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "evaluate_rag.py"


@pytest.fixture(scope="module")
def evaluate_rag():
    spec = importlib.util.spec_from_file_location("evaluate_rag_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _item(**overrides) -> RAGEvalItem:
    data = {
        "id": "S08",
        "type": "simple",
        "source_type": "native",
        "question": "Tổng giá trị hợp đồng là bao nhiêu?",
        "reference_answer": "850.000.000 VNĐ",
        "expected_facts": [["850.000.000"]],
        "evidence": [{"filename": "hop_dong.pdf", "anchor": "Tổng giá trị hợp đồng: 850.000.000"}],
    }
    data.update(overrides)
    return RAGEvalItem.model_validate(data)


class _FakeService:
    def __init__(self, answer: str, insufficient: bool, evidence_ids, cited_ids):
        self._answer, self._insufficient = answer, insufficient
        self._evidence_ids, self._cited_ids = evidence_ids, cited_ids
        self.queries = []

    def answer_query_with_evidence(self, request):
        self.queries.append(request.query)
        metadata = SimpleNamespace(
            route="simple", sub_queries=[request.query], execution_time_ms=123.4,
            llm_calls=2, prompt_tokens=900, completion_tokens=60, total_tokens=960,
        )
        response = SimpleNamespace(
            answer=self._answer,
            insufficient_evidence=self._insufficient,
            citations=[SimpleNamespace(chunk_id=c) for c in self._cited_ids],
            metadata=metadata,
        )
        evidence = [{"chunk_id": c, "text": f"text {c}"} for c in self._evidence_ids]
        return response, evidence


_CHUNKS = [{"chunk_id": "c1", "filename": "hop_dong.pdf", "text": "3.1 Tổng giá trị hợp đồng: 850.000.000 VNĐ"}]


def test_evaluate_item_scores_answer_and_records_usage(evaluate_rag):
    service = _FakeService("Tổng giá trị là 850.000.000 VNĐ.", False, ["c1", "c9"], ["c1"])
    row = evaluate_rag.evaluate_item(service, _item(), _CHUNKS, ragas_scorer=None)

    assert service.queries == ["Tổng giá trị hợp đồng là bao nhiêu?"]
    assert row["correct_behaviour"] is True
    assert row["fact_recall"] == 1.0
    assert row["evidence_retrieved"] == 1.0
    assert row["citation_precision"] == 1.0
    assert (row["latency_ms"], row["llm_calls"], row["total_tokens"]) == (123.4, 2, 960)


def test_evaluate_item_records_pipeline_errors_instead_of_crashing(evaluate_rag):
    class _Broken:
        def answer_query_with_evidence(self, request):
            raise RuntimeError("Qdrant unreachable")

    row = evaluate_rag.evaluate_item(_Broken(), _item(), _CHUNKS, ragas_scorer=None)
    assert row["correct_behaviour"] is False
    assert "Qdrant unreachable" in row["error"]


def test_evaluate_item_passes_full_contexts_to_ragas(evaluate_rag):
    calls = []

    class _Scorer:
        def score(self, **kwargs):
            calls.append(kwargs)
            return {"faithfulness": 1.0, "context_recall": 0.5, "factual_correctness": 0.8, "ragas_errors": {}}

    service = _FakeService("850.000.000 VNĐ", False, ["c1"], ["c1"])
    row = evaluate_rag.evaluate_item(service, _item(), _CHUNKS, ragas_scorer=_Scorer())

    assert calls[0]["retrieved_contexts"] == ["text c1"]
    assert calls[0]["reference"] == "850.000.000 VNĐ"
    assert row["faithfulness"] == 1.0


def test_write_reports_creates_json_and_markdown(evaluate_rag, tmp_path):
    service = _FakeService("850.000.000 VNĐ", False, ["c1"], ["c1"])
    results = [evaluate_rag.evaluate_item(service, _item(), _CHUNKS, ragas_scorer=None)]
    report = {
        "config": {
            "timestamp": "2026-12-04 10:00:00", "git_commit": "abc123", "dataset_version": "1.0",
            "items_evaluated": 1, "llm_model": "m", "top_k": 5, "enable_reranking": True, "ragas_model": None,
        },
        "summary": aggregate_results(results),
        "results": results,
    }
    evaluate_rag.write_reports(report, tmp_path, "unit")

    saved = json.loads((tmp_path / "rag_eval_report_unit.json").read_text(encoding="utf-8"))
    assert saved["summary"]["overall"]["count"] == 1
    markdown = (tmp_path / "rag_eval_report_unit.md").read_text(encoding="utf-8")
    assert "| S08 | simple | native | yes |" in markdown


def test_script_stops_before_any_query_when_llm_is_not_configured(evaluate_rag, monkeypatch):
    remote_without_key = OpenAICompatibleLLMClient(base_url="https://api.example.com/v1", api_key="")
    monkeypatch.setattr(evaluate_rag, "get_llm_client", lambda: remote_without_key)
    monkeypatch.setattr(evaluate_rag, "load_indexed_chunks", lambda: pytest.fail("must not touch Qdrant"))
    monkeypatch.setattr(sys, "argv", ["evaluate_rag.py", "--ids", "S01"])

    with pytest.raises(SystemExit) as exc:
        evaluate_rag.main()
    assert exc.value.code == 2


def test_check_configuration_allows_local_endpoint_without_key():
    OpenAICompatibleLLMClient(base_url="http://localhost:8000/v1", api_key="").check_configuration()
    with pytest.raises(LLMClientError):
        OpenAICompatibleLLMClient(base_url="https://api.example.com/v1", api_key="").check_configuration()


def test_ragas_scorer_builds_offline_and_skips_refusals():
    pytest.importorskip("ragas")
    from app.evaluation.ragas_metrics import RagasScorer

    scorer = RagasScorer(model="judge-model", base_url="http://localhost:9/v1", api_key=None)
    result = scorer.score(
        question="q", answer="Không đủ bằng chứng", reference="r", retrieved_contexts=["ctx"], answered=False
    )
    assert result == {"faithfulness": None, "context_recall": None, "factual_correctness": None, "ragas_errors": {}}


def test_ragas_scorer_reports_judge_failures_per_metric():
    """An unreachable judge must yield None scores with recorded errors, not abort the run."""
    pytest.importorskip("ragas")
    from app.evaluation.ragas_metrics import RagasScorer

    scorer = RagasScorer(
        model="judge-model", base_url="http://127.0.0.1:9/v1", api_key=None, timeout_seconds=2, max_retries=0
    )
    result = scorer.score(
        question="q", answer="850.000.000", reference="850.000.000", retrieved_contexts=["ctx"], answered=True
    )
    assert result["faithfulness"] is None and result["factual_correctness"] is None
    assert set(result["ragas_errors"]) == {"faithfulness", "context_recall", "factual_correctness"}
