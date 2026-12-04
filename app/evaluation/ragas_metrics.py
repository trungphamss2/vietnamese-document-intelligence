"""Optional LLM-judged metrics via RAGAS (install with: pip install -r requirements-eval.txt).

Metrics, all judged by an OpenAI-compatible LLM (no embedding model needed):
- faithfulness: share of the answer's claims supported by the retrieved contexts (hallucination check)
- context_recall: share of the reference answer's claims found in the retrieved contexts
- factual_correctness: claim-level F1 between the answer and the reference answer
"""

import os
from typing import Any, Dict, List, Optional

# RAGAS sends anonymous usage analytics by default; evaluation data stays local.
os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")

RAGAS_METRIC_NAMES = ("faithfulness", "context_recall", "factual_correctness")


class RagasScorer:
    """Score one RAG answer with RAGAS metrics using the given OpenAI-compatible judge LLM."""

    def __init__(
        self,
        model: str,
        base_url: str,
        api_key: Optional[str],
        timeout_seconds: float = 120.0,
        max_retries: int = 2,
    ) -> None:
        try:
            from openai import OpenAI
            from ragas.llms import llm_factory
            from ragas.metrics.collections import ContextRecall, FactualCorrectness, Faithfulness
        except ImportError as exc:  # pragma: no cover - depends on optional extras
            raise RuntimeError("RAGAS is not installed. Run: pip install -r requirements-eval.txt") from exc

        # Local OpenAI-compatible servers (vLLM) accept any key; the OpenAI SDK still requires one.
        client = OpenAI(
            base_url=base_url, api_key=api_key or "not-needed", timeout=timeout_seconds, max_retries=max_retries
        )
        llm = llm_factory(model, client=client)
        self.model = model
        self._faithfulness = Faithfulness(llm=llm)
        self._context_recall = ContextRecall(llm=llm)
        self._factual_correctness = FactualCorrectness(llm=llm)

    def score(
        self,
        *,
        question: str,
        answer: str,
        reference: str,
        retrieved_contexts: List[str],
        answered: bool,
    ) -> Dict[str, Any]:
        """Return metric values (None when not applicable) and any per-metric errors."""
        scores: Dict[str, Any] = {name: None for name in RAGAS_METRIC_NAMES}
        errors: Dict[str, str] = {}
        if not answered or not answer.strip():
            return {**scores, "ragas_errors": errors}  # refusals have no claims to judge

        def run(name: str, fn, **kwargs) -> None:
            try:
                scores[name] = float(fn(**kwargs).value)
            except Exception as exc:  # one failing metric must not abort the evaluation run
                errors[name] = f"{type(exc).__name__}: {exc}"[:300]

        if retrieved_contexts:
            run("faithfulness", self._faithfulness.score,
                user_input=question, response=answer, retrieved_contexts=retrieved_contexts)
            run("context_recall", self._context_recall.score,
                user_input=question, retrieved_contexts=retrieved_contexts, reference=reference)
        run("factual_correctness", self._factual_correctness.score, response=answer, reference=reference)
        return {**scores, "ragas_errors": errors}
