"""Tests for the RAG evaluation set and its deterministic scoring (pre-Milestone 06)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.evaluation.rag_eval import (
    RAGEvalItem,
    aggregate_results,
    fact_present,
    load_eval_dataset,
    normalize_for_match,
    resolve_evidence,
    score_item,
)
from app.services.document_parser import DocumentParser
from app.services.text_chunker import IntelligentTextChunker

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"


def _item(**overrides) -> RAGEvalItem:
    data = {
        "id": "T1",
        "type": "simple",
        "source_type": "native",
        "question": "q",
        "reference_answer": "a",
        "expected_facts": [["850.000.000", "850 triệu"]],
        "evidence": [{"filename": "hop_dong.pdf", "anchor": "Tổng giá trị hợp đồng: 850.000.000"}],
    }
    data.update(overrides)
    return RAGEvalItem.model_validate(data)


# --- dataset -----------------------------------------------------------------------------------


def test_dataset_loads_and_covers_every_question_type():
    dataset = load_eval_dataset()
    types = {item.type for item in dataset.items}
    sources = {item.source_type for item in dataset.items}
    assert types == {"simple", "multi_hop", "unanswerable"}
    assert sources == {"native", "scanned", "mixed"}
    assert len(dataset.items) >= 40


def test_dataset_only_references_existing_demo_files():
    known = {p.name for p in RAW_DIR.rglob("*") if p.is_file() and p.suffix in {".pdf", ".docx", ".xlsx"}}
    for item in load_eval_dataset().items:
        for ref in item.evidence:
            assert ref.filename in known, f"{item.id}: unknown file {ref.filename}"


def test_native_evidence_anchors_resolve_against_current_chunking():
    """Every anchor in a native (non-OCR) document must match a chunk produced by the current pipeline."""
    parser, chunker = DocumentParser(), IntelligentTextChunker()
    chunks = []
    for path in sorted(RAW_DIR.rglob("*")):
        if path.suffix not in {".pdf", ".docx", ".xlsx"} or "scan" in path.name:
            continue
        parsed = parser.parse(filename=path.name, content=path.read_bytes(), enable_ocr=False)
        chunks.extend(c.model_dump() for c in chunker.chunk_document(parsed, document_id=f"doc_{path.stem}"))

    unresolved = []
    for item in load_eval_dataset().items:
        native_refs = [r for r in item.evidence if "scan" not in r.filename]
        probe = item.model_copy(update={"evidence": native_refs})
        for ref, ids in zip(native_refs, resolve_evidence(probe, chunks)):
            if not ids:
                unresolved.append((item.id, ref.anchor))
    assert unresolved == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "unanswerable"},  # unanswerable items must not carry facts/evidence
        {"evidence": []},  # answerable items need evidence
        {"expected_facts": []},  # answerable items need facts
        {"expected_facts": [[]]},  # empty fact group
        {"expected_facts": [["  "]]},  # blank variant
    ],
)
def test_invalid_items_are_rejected(overrides):
    with pytest.raises(ValidationError):
        _item(**overrides)


# --- matching ----------------------------------------------------------------------------------


def test_normalize_unifies_soft_hyphen_dashes_spacing_and_case():
    assert normalize_for_match("Nghị định 13/2023/NĐ­CP") == normalize_for_match("nghị định 13/2023/NĐ-CP")
    assert normalize_for_match("On–Premise\n  hoặc\xa0Cloud") == "on-premise hoặc cloud"


def test_fact_present_accepts_any_variant():
    assert fact_present("Giá trị là 850 triệu đồng", ["850.000.000", "850 triệu"])
    assert not fact_present("Giá trị là 800 triệu đồng", ["850.000.000", "850 triệu"])


def test_resolve_evidence_is_scoped_to_the_named_file():
    item = _item()
    chunks = [
        {"chunk_id": "a", "filename": "hop_dong.pdf", "text": "3.1 Tổng giá trị   hợp đồng: 850.000.000 VNĐ"},
        {"chunk_id": "b", "filename": "khac.pdf", "text": "Tổng giá trị hợp đồng: 850.000.000"},
    ]
    assert resolve_evidence(item, chunks) == [{"a"}]


# --- scoring -----------------------------------------------------------------------------------


def test_score_answerable_item():
    item = _item(
        expected_facts=[["850.000.000"], ["VAT 10%", "GTGT 10%"]],
        evidence=[
            {"filename": "a.pdf", "anchor": "x"},
            {"filename": "b.pdf", "anchor": "y"},
        ],
    )
    row = score_item(
        item,
        answer="Tổng giá trị là 850.000.000 VNĐ.",
        insufficient_evidence=False,
        cited_chunk_ids=["c1", "noise"],
        retrieved_chunk_ids=["c1", "c2", "noise"],
        evidence_sets=[{"c1"}, {"c3"}],
    )
    assert row["correct_behaviour"] is True
    assert row["fact_recall"] == 0.5
    assert row["evidence_retrieved"] == 0.5
    assert row["evidence_cited"] == 0.5
    assert row["citation_precision"] == 0.5
    assert row["unresolved_anchors"] == 0


def test_refusing_an_answerable_question_scores_zero_facts():
    row = score_item(
        _item(),
        answer="850.000.000",  # text is ignored once the system says evidence is insufficient
        insufficient_evidence=True,
        cited_chunk_ids=[],
        retrieved_chunk_ids=[],
        evidence_sets=[{"c1"}],
    )
    assert row["correct_behaviour"] is False
    assert row["fact_recall"] == 0.0
    assert row["citation_precision"] is None


def test_unresolved_anchors_are_excluded_not_counted_as_retrieval_misses():
    row = score_item(
        _item(evidence=[{"filename": "a.pdf", "anchor": "x"}, {"filename": "b.pdf", "anchor": "y"}]),
        answer="850.000.000",
        insufficient_evidence=False,
        cited_chunk_ids=["c1"],
        retrieved_chunk_ids=["c1"],
        evidence_sets=[{"c1"}, set()],
    )
    assert row["evidence_retrieved"] == 1.0
    assert row["unresolved_anchors"] == 1


def test_unanswerable_item_is_correct_only_when_refused():
    item = _item(type="unanswerable", expected_facts=[], evidence=[])
    kwargs = dict(answer="", cited_chunk_ids=[], retrieved_chunk_ids=[], evidence_sets=[])
    assert score_item(item, insufficient_evidence=True, **kwargs)["correct_behaviour"] is True
    assert score_item(item, insufficient_evidence=False, **kwargs)["correct_behaviour"] is False


def test_aggregate_reports_refusal_error_rates_and_groups():
    rows = [
        {"id": "1", "type": "simple", "source_type": "native", "answered": True, "correct_behaviour": True,
         "fact_recall": 1.0, "latency_ms": 100.0, "total_tokens": 500},
        {"id": "2", "type": "simple", "source_type": "scanned", "answered": False, "correct_behaviour": False,
         "fact_recall": 0.0, "latency_ms": 300.0, "total_tokens": None},
        {"id": "3", "type": "unanswerable", "source_type": "native", "answered": True, "correct_behaviour": False},
        {"id": "4", "type": "unanswerable", "source_type": "native", "answered": False, "correct_behaviour": True},
    ]
    summary = aggregate_results(rows)

    assert summary["false_refusal_rate"] == 0.5
    assert summary["unsupported_answer_rate"] == 0.5
    assert summary["overall"]["correct_behaviour_rate"] == 0.5
    assert summary["by_type"]["simple"]["mean_fact_recall"] == 0.5
    assert summary["by_type"]["simple"]["mean_latency_ms"] == 200.0
    assert summary["by_type"]["simple"]["mean_total_tokens"] == 500
    assert summary["by_source_type"]["scanned"]["count"] == 1


def test_aggregate_counts_answers_flagged_by_the_numeric_guardrail():
    rows = [
        {"id": "S1", "type": "simple", "source_type": "native", "answered": True, "correct_behaviour": True,
         "unsupported_numbers": ["03"]},
        {"id": "S2", "type": "simple", "source_type": "native", "answered": True, "correct_behaviour": True,
         "unsupported_numbers": []},
        {"id": "S3", "type": "simple", "source_type": "native", "answered": True, "correct_behaviour": True},
    ]

    assert aggregate_results(rows)["numeric_guardrail_flags"] == 1
