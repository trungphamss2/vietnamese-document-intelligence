"""Question-answer evaluation set and deterministic scoring for the Agentic RAG pipeline.

The scores here need no LLM judge, so they are cheap and reproducible. They are rough signals:
``fact_recall`` only checks that required facts (numbers, names) appear in the answer. LLM-judged
metrics (RAGAS) are computed separately by ``scripts/evaluate_rag.py``.
"""

import json
import re
import unicodedata
from pathlib import Path
from statistics import mean
from typing import Any, Dict, Iterable, List, Literal, Mapping, Optional, Sequence, Set

from pydantic import BaseModel, Field, model_validator

DEFAULT_DATASET_PATH = Path(__file__).resolve().parents[2] / "data" / "ground_truth" / "rag_eval_dataset.json"

# Soft hyphen (native PDFs use it as a visible hyphen), Unicode hyphens/dashes and minus sign
_DASHES_RE = re.compile("[­‐-―−]")
_SPACES_RE = re.compile(r"\s+")

QuestionType = Literal["simple", "multi_hop", "unanswerable"]
SourceType = Literal["native", "scanned", "mixed"]


def normalize_for_match(text: str) -> str:
    """Normalize text so anchors and facts match regardless of hyphen glyphs, spacing and case."""
    text = unicodedata.normalize("NFC", text or "")
    text = text.replace("\xa0", " ")
    text = _DASHES_RE.sub("-", text)
    text = _SPACES_RE.sub(" ", text)
    return text.strip().casefold()


class EvidenceRef(BaseModel):
    """One required piece of evidence: a text anchor that must occur in a chunk of ``filename``."""

    filename: str = Field(..., min_length=1)
    anchor: str = Field(..., min_length=1)


class RAGEvalItem(BaseModel):
    """One evaluation question with its reference answer, required facts and evidence anchors."""

    id: str = Field(..., min_length=1)
    type: QuestionType
    source_type: SourceType
    question: str = Field(..., min_length=1)
    reference_answer: str = Field(..., min_length=1)
    expected_facts: List[List[str]] = Field(default_factory=list)
    evidence: List[EvidenceRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_consistency(self) -> "RAGEvalItem":
        if self.type == "unanswerable":
            if self.expected_facts or self.evidence:
                raise ValueError(f"{self.id}: unanswerable items must not list facts or evidence")
        else:
            if not self.evidence:
                raise ValueError(f"{self.id}: answerable items need at least one evidence anchor")
            if not self.expected_facts:
                raise ValueError(f"{self.id}: answerable items need at least one expected fact")
        for group in self.expected_facts:
            if not group or not all(isinstance(v, str) and v.strip() for v in group):
                raise ValueError(f"{self.id}: every expected fact needs at least one non-empty variant")
        return self


class RAGEvalDataset(BaseModel):
    """The full evaluation set."""

    version: str
    items: List[RAGEvalItem]

    @model_validator(mode="after")
    def _check_unique_ids(self) -> "RAGEvalDataset":
        ids = [item.id for item in self.items]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"Duplicate evaluation item ids: {duplicates}")
        return self


def load_eval_dataset(path: Optional[Path] = None) -> RAGEvalDataset:
    """Load and validate the evaluation set (defaults to data/ground_truth/rag_eval_dataset.json)."""
    dataset_path = Path(path) if path else DEFAULT_DATASET_PATH
    with open(dataset_path, encoding="utf-8") as f:
        return RAGEvalDataset.model_validate(json.load(f))


def resolve_evidence(item: RAGEvalItem, chunks: Iterable[Mapping[str, Any]]) -> List[Set[str]]:
    """For each evidence anchor, return the ids of the indexed chunks of that file containing it.

    An empty set means the anchor matched no indexed chunk (wrong anchor, or OCR text changed).
    """
    chunk_list = list(chunks)
    resolved: List[Set[str]] = []
    for ref in item.evidence:
        anchor = normalize_for_match(ref.anchor)
        resolved.append(
            {
                str(c["chunk_id"])
                for c in chunk_list
                if c.get("filename") == ref.filename and anchor in normalize_for_match(str(c.get("text", "")))
            }
        )
    return resolved


def fact_present(answer: str, variants: Sequence[str]) -> bool:
    """True when any accepted variant of a fact appears in the answer."""
    normalized_answer = normalize_for_match(answer)
    return any(normalize_for_match(v) in normalized_answer for v in variants)


def _fraction(hits: int, total: int) -> Optional[float]:
    return hits / total if total else None


def score_item(
    item: RAGEvalItem,
    *,
    answer: str,
    insufficient_evidence: bool,
    cited_chunk_ids: Sequence[str],
    retrieved_chunk_ids: Sequence[str],
    evidence_sets: Sequence[Set[str]],
) -> Dict[str, Any]:
    """Score one RAG answer against its evaluation item.

    - ``correct_behaviour``: answerable -> answered; unanswerable -> refused (insufficient evidence).
    - ``fact_recall``: share of required facts found in the answer (0 when the system refused).
    - ``evidence_retrieved``: share of evidence pieces present among the retrieved evidence chunks.
    - ``evidence_cited``: share of evidence pieces covered by the answer's citations.
    - ``citation_precision``: share of cited chunks that are known evidence (None without citations).
    Evidence anchors that resolved to no indexed chunk are excluded and reported as ``unresolved_anchors``.
    """
    result: Dict[str, Any] = {
        "id": item.id,
        "type": item.type,
        "source_type": item.source_type,
        "answered": not insufficient_evidence,
    }

    if item.type == "unanswerable":
        result.update(
            correct_behaviour=insufficient_evidence,
            fact_recall=None,
            evidence_retrieved=None,
            evidence_cited=None,
            citation_precision=None,
            unresolved_anchors=0,
        )
        return result

    resolved = [s for s in evidence_sets if s]
    retrieved = set(retrieved_chunk_ids)
    cited = set(cited_chunk_ids)
    all_evidence_ids = set().union(*resolved) if resolved else set()

    facts_found = 0 if insufficient_evidence else sum(fact_present(answer, g) for g in item.expected_facts)

    result.update(
        correct_behaviour=not insufficient_evidence,
        fact_recall=facts_found / len(item.expected_facts),
        evidence_retrieved=_fraction(sum(bool(s & retrieved) for s in resolved), len(resolved)),
        evidence_cited=_fraction(sum(bool(s & cited) for s in resolved), len(resolved)),
        citation_precision=_fraction(len(cited & all_evidence_ids), len(cited)) if resolved else None,
        unresolved_anchors=len(evidence_sets) - len(resolved),
    )
    return result


_MEAN_FIELDS = (
    "fact_recall",
    "evidence_retrieved",
    "evidence_cited",
    "citation_precision",
    "latency_ms",
    "total_tokens",
    "llm_calls",
    "evidence_chars",
    "compressed_evidence_chars",
)


def _summarize(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {"count": len(rows)}
    behaviour = [r["correct_behaviour"] for r in rows if r.get("correct_behaviour") is not None]
    summary["correct_behaviour_rate"] = _fraction(sum(behaviour), len(behaviour))
    for field in _MEAN_FIELDS:
        values = [r[field] for r in rows if r.get(field) is not None]
        summary[f"mean_{field}"] = round(mean(values), 4) if values else None
    for field in ("faithfulness", "context_recall", "factual_correctness"):
        values = [r[field] for r in rows if isinstance(r.get(field), (int, float))]
        if values:
            summary[f"mean_{field}"] = round(mean(values), 4)
    return summary


def aggregate_results(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Summaries overall, per question type and per source type, plus refusal error rates."""
    answerable = [r for r in results if r["type"] != "unanswerable"]
    unanswerable = [r for r in results if r["type"] == "unanswerable"]
    return {
        "overall": _summarize(results),
        "by_type": {t: _summarize([r for r in results if r["type"] == t]) for t in sorted({r["type"] for r in results})},
        "by_source_type": {
            s: _summarize([r for r in results if r["source_type"] == s]) for s in sorted({r["source_type"] for r in results})
        },
        # Answerable question refused / unanswerable question answered (likely hallucination)
        "false_refusal_rate": _fraction(sum(not r["answered"] for r in answerable), len(answerable)),
        "unsupported_answer_rate": _fraction(sum(r["answered"] for r in unanswerable), len(unanswerable)),
        "errors": sum(1 for r in results if r.get("error")),
        # Answers whose numbers were still not found in the cited evidence (guardrail on)
        "numeric_guardrail_flags": sum(1 for r in results if r.get("unsupported_numbers")),
    }
