"""End-to-end Agentic RAG evaluation on data/ground_truth/rag_eval_dataset.json (Milestone 06 baseline).

Prerequisites:
  1. Qdrant running and the demo documents indexed:  python scripts/index_demo_dataset.py
  2. An LLM configured in .env: LLM_API_KEY (+ LLM_MODEL / LLM_BASE_URL), or a local vLLM LLM_BASE_URL
  3. Optional, for --ragas:  pip install -r requirements-eval.txt

Usage:
  python scripts/evaluate_rag.py                      # deterministic metrics, tag "baseline"
  python scripts/evaluate_rag.py --ragas              # + LLM-judged RAGAS metrics
  python scripts/evaluate_rag.py --ids S01,M03,U01    # a subset (smoke test)
  python scripts/evaluate_rag.py --tag compression    # compare runs by tag

Writes data/rag_eval_report_<tag>.json and .md. Every question costs LLM calls (router + generation,
more for multi-hop); --ragas adds several judge calls per answered question.
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings  # noqa: E402
from app.core.exceptions import LLMClientError  # noqa: E402
from app.evaluation.rag_eval import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    RAGEvalItem,
    aggregate_results,
    load_eval_dataset,
    resolve_evidence,
    score_item,
)
from app.schemas.rag import RAGQueryRequest  # noqa: E402
from app.services.agentic_rag_service import AgenticRAGService  # noqa: E402
from app.services.bm25_service import BM25Service  # noqa: E402
from app.services.llm_service import get_llm_client  # noqa: E402
from app.services.vector_store import QdrantVectorStore  # noqa: E402


def _fail(message: str) -> None:
    print(f"[ERROR] {message}", file=sys.stderr)
    sys.exit(2)


def load_indexed_chunks() -> List[Dict[str, Any]]:
    """All chunk payloads in the Qdrant collection, after checking BM25 holds the same chunk_ids."""
    vector_store = QdrantVectorStore.get_instance()
    chunks: List[Dict[str, Any]] = []
    offset = None
    while True:
        points, offset = vector_store.client.scroll(
            vector_store.collection_name, limit=256, offset=offset, with_payload=True, with_vectors=False
        )
        chunks.extend(p.payload for p in points)
        if offset is None:
            break

    qdrant_ids = {c["chunk_id"] for c in chunks}
    bm25_ids = set(BM25Service.get_instance().chunks)
    if not qdrant_ids:
        _fail("The Qdrant collection is empty. Run: python scripts/index_demo_dataset.py")
    if qdrant_ids != bm25_ids:
        _fail(
            f"Qdrant ({len(qdrant_ids)} chunks) and BM25 ({len(bm25_ids)} chunks, "
            f"{len(qdrant_ids & bm25_ids)} shared) are out of sync, so hybrid search results would be "
            "unreliable. Re-index both with: python scripts/index_demo_dataset.py"
        )
    return chunks


def _git_commit() -> Optional[str]:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        return None


def evaluate_item(
    service: AgenticRAGService,
    item: RAGEvalItem,
    chunks: List[Dict[str, Any]],
    ragas_scorer: Any,
) -> Dict[str, Any]:
    evidence_sets = resolve_evidence(item, chunks)
    try:
        response, evidence_chunks = service.answer_query_with_evidence(RAGQueryRequest(query=item.question))
    except Exception as exc:
        return {
            "id": item.id, "type": item.type, "source_type": item.source_type,
            "answered": False, "correct_behaviour": False,
            "error": f"{type(exc).__name__}: {exc}"[:500],
        }

    row = score_item(
        item,
        answer=response.answer,
        insufficient_evidence=response.insufficient_evidence,
        cited_chunk_ids=[c.chunk_id for c in response.citations],
        retrieved_chunk_ids=[c["chunk_id"] for c in evidence_chunks],
        evidence_sets=evidence_sets,
    )
    meta = response.metadata
    row.update(
        question=item.question,
        answer=response.answer,
        route=meta.route,
        sub_queries=meta.sub_queries,
        latency_ms=meta.execution_time_ms,
        llm_calls=meta.llm_calls,
        prompt_tokens=meta.prompt_tokens,
        completion_tokens=meta.completion_tokens,
        total_tokens=meta.total_tokens,
        cited_chunk_ids=[c.chunk_id for c in response.citations],
        retrieved_chunk_ids=[c["chunk_id"] for c in evidence_chunks],
    )
    if ragas_scorer is not None and item.type != "unanswerable":
        row.update(
            ragas_scorer.score(
                question=item.question,
                answer=response.answer,
                reference=item.reference_answer,
                retrieved_contexts=[str(c.get("text", "")) for c in evidence_chunks],
                answered=not response.insufficient_evidence,
            )
        )
    return row


def _pct(value: Optional[float]) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _num(value: Optional[float], digits: int = 0) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def write_reports(report: Dict[str, Any], out_dir: Path, tag: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"rag_eval_report_{tag}.json"
    md_path = out_dir / f"rag_eval_report_{tag}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    summary, cfg = report["summary"], report["config"]
    lines = [
        f"# Agentic RAG Evaluation Report ({tag})",
        "",
        f"- **Date**: {cfg['timestamp']}  |  **Commit**: `{cfg['git_commit']}`  |  **Dataset**: v{cfg['dataset_version']} ({cfg['items_evaluated']} questions)",
        f"- **LLM**: `{cfg['llm_model']}`  |  **top_k**: {cfg['top_k']}  |  **reranking**: {cfg['enable_reranking']}  |  **RAGAS**: {cfg['ragas_model'] or 'off'}",
        "",
        "## Behaviour",
        "",
        f"- False refusal rate (answerable questions refused): **{_pct(summary['false_refusal_rate'])}**",
        f"- Unsupported answer rate (unanswerable questions answered): **{_pct(summary['unsupported_answer_rate'])}**",
        f"- Errors: **{summary['errors']}**",
        "",
        "## Metrics by group",
        "",
        "| Group | N | Correct behaviour | Fact recall | Evidence retrieved | Evidence cited | Citation precision | Faithfulness | Context recall | Factual correctness | Avg latency | Avg tokens |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    groups = [("overall", summary["overall"])]
    groups += [(f"type: {k}", v) for k, v in summary["by_type"].items()]
    groups += [(f"source: {k}", v) for k, v in summary["by_source_type"].items()]
    for name, g in groups:
        lines.append(
            f"| {name} | {g['count']} | {_pct(g['correct_behaviour_rate'])} | {_pct(g['mean_fact_recall'])} | "
            f"{_pct(g['mean_evidence_retrieved'])} | {_pct(g['mean_evidence_cited'])} | {_pct(g['mean_citation_precision'])} | "
            f"{_pct(g.get('mean_faithfulness'))} | {_pct(g.get('mean_context_recall'))} | {_pct(g.get('mean_factual_correctness'))} | "
            f"{_num(g['mean_latency_ms'])} ms | {_num(g['mean_total_tokens'])} |"
        )
    lines += [
        "",
        "## Per question",
        "",
        "| ID | Type | Source | Correct | Facts | Retrieved | Cited | Latency | Tokens | Error |",
        "| --- | --- | --- | :---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in report["results"]:
        lines.append(
            f"| {r['id']} | {r['type']} | {r['source_type']} | {'yes' if r.get('correct_behaviour') else 'no'} | "
            f"{_pct(r.get('fact_recall'))} | {_pct(r.get('evidence_retrieved'))} | {_pct(r.get('evidence_cited'))} | "
            f"{_num(r.get('latency_ms'))} ms | {_num(r.get('total_tokens'))} | {r.get('error', '')} |"
        )
    lines += [
        "",
        "Metric definitions: see `app/evaluation/rag_eval.py` (deterministic) and `app/evaluation/ragas_metrics.py` (LLM-judged).",
        "",
    ]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[Reports] {json_path}\n[Reports] {md_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--tag", default="baseline", help="Report name suffix, e.g. baseline / compression")
    parser.add_argument("--ids", help="Comma-separated item ids to run (default: all)")
    parser.add_argument("--limit", type=int, help="Run only the first N items")
    parser.add_argument("--ragas", action="store_true", help="Add LLM-judged RAGAS metrics")
    parser.add_argument("--ragas-model", help="Judge model for RAGAS (default: LLM_MODEL)")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "data")
    args = parser.parse_args()

    dataset = load_eval_dataset(args.dataset)
    items = dataset.items
    if args.ids:
        wanted = {i.strip() for i in args.ids.split(",") if i.strip()}
        unknown = wanted - {i.id for i in items}
        if unknown:
            _fail(f"Unknown item ids: {sorted(unknown)}")
        items = [i for i in items if i.id in wanted]
    if args.limit:
        items = items[: args.limit]

    llm_client = get_llm_client()
    try:
        llm_client.check_configuration()
    except LLMClientError as exc:
        _fail(f"LLM is not configured: {exc}")

    chunks = load_indexed_chunks()
    indexed_files = {c.get("filename") for c in chunks}
    missing = sorted({r.filename for i in items for r in i.evidence} - indexed_files)
    if missing:
        _fail(f"Documents used by the evaluation set are not indexed: {missing}. Run scripts/index_demo_dataset.py")

    ragas_scorer = None
    if args.ragas:
        from app.evaluation.ragas_metrics import RagasScorer

        ragas_scorer = RagasScorer(
            model=args.ragas_model or settings.LLM_MODEL,
            base_url=settings.LLM_BASE_URL,
            api_key=settings.LLM_API_KEY,
        )

    service = AgenticRAGService(llm_client=llm_client)
    print(f"Evaluating {len(items)} questions with LLM '{llm_client.model}'...")
    results = []
    started = time.perf_counter()
    for n, item in enumerate(items, start=1):
        row = evaluate_item(service, item, chunks, ragas_scorer)
        results.append(row)
        status = "ERROR" if row.get("error") else ("ok" if row.get("correct_behaviour") else "WRONG")
        print(f"  [{n}/{len(items)}] {item.id} ({item.type}): {status}", flush=True)

    unresolved = [(r["id"], r["unresolved_anchors"]) for r in results if r.get("unresolved_anchors")]
    if unresolved:
        print(f"[WARNING] Evidence anchors matched no indexed chunk (check OCR text / anchors): {unresolved}")

    report = {
        "config": {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "git_commit": _git_commit(),
            "dataset": str(args.dataset),
            "dataset_version": dataset.version,
            "items_evaluated": len(items),
            "llm_model": llm_client.model,
            "llm_base_url_is_local": llm_client._is_local_endpoint(),
            "top_k": settings.RAG_DEFAULT_TOP_K,
            "candidate_limit": settings.RAG_CANDIDATE_LIMIT,
            "enable_reranking": settings.RAG_ENABLE_RERANKING,
            "max_evidence_chunks": settings.RAG_MAX_EVIDENCE_CHUNKS,
            "ragas_model": ragas_scorer.model if ragas_scorer else None,
            "wall_time_s": round(time.perf_counter() - started, 1),
        },
        "summary": aggregate_results(results),
        "results": results,
    }
    write_reports(report, args.output_dir, args.tag)


if __name__ == "__main__":
    main()
