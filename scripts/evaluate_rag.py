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
  python scripts/evaluate_rag.py --resume             # continue a run stopped by a daily quota

Writes data/rag_eval_report_<tag>.json and .md. Every question costs LLM calls (router + generation,
more for multi-hop); --ragas adds several judge calls per answered question. When the provider reports
an exhausted quota (e.g. OpenRouter's 50 free requests/day) the run stops, saves what it has, and
--resume continues with the remaining questions later.
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings  # noqa: E402
from app.core.exceptions import LLMClientError, LLMRateLimitError  # noqa: E402
from app.evaluation.rag_eval import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    RAGEvalItem,
    aggregate_results,
    load_eval_dataset,
    resolve_evidence,
    score_item,
)
from app.schemas.chunk import HybridSearchRequest  # noqa: E402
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
    except LLMRateLimitError as exc:
        if exc.quota_exhausted:
            raise  # stop the whole run; retrying other questions would fail the same way
        return {
            "id": item.id, "type": item.type, "source_type": item.source_type,
            "answered": False, "correct_behaviour": False,
            "error": f"{type(exc).__name__}: {exc}"[:500],
        }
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
        evidence_chars=meta.evidence_chars,
        compressed_evidence_chars=meta.compressed_evidence_chars,
        unsupported_numbers=meta.unsupported_numbers,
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


def run_items(
    service: Any,
    items: List[RAGEvalItem],
    chunks: List[Dict[str, Any]],
    ragas_scorer: Any,
    delay_seconds: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """Evaluate items in order; stop early (returning the reason) when the provider quota is exhausted."""
    results: List[Dict[str, Any]] = []
    for n, item in enumerate(items, start=1):
        if n > 1 and delay_seconds > 0:
            sleep(delay_seconds)  # stay under per-minute rate limits
        try:
            row = evaluate_item(service, item, chunks, ragas_scorer)
        except LLMRateLimitError as exc:
            print(f"[STOP] {exc}")
            return results, str(exc)
        results.append(row)
        status = "ERROR" if row.get("error") else ("ok" if row.get("correct_behaviour") else "WRONG")
        print(f"  [{n}/{len(items)}] {item.id} ({item.type}): {status}", flush=True)
    return results, None


def load_previous_results(
    path: Path,
    llm_model: str,
    context_compression: bool = False,
    numeric_guardrail: bool = False,
    self_contained_followup: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """Successful rows of an earlier report for --resume (errored questions are run again).

    The earlier report must come from the same LLM and the same M06 feature flags, so one report never
    mixes runs. Reports written before a flag existed ran with it off.
    """
    if not path.exists():
        return {}
    previous = json.loads(path.read_text(encoding="utf-8"))
    previous_config = previous.get("config", {})
    previous_model = previous_config.get("llm_model")
    if previous_model != llm_model:
        _fail(f"{path.name} was produced with LLM '{previous_model}', not '{llm_model}'; use another --tag.")
    for key, setting, current in (
        ("context_compression", "RAG_ENABLE_CONTEXT_COMPRESSION", context_compression),
        ("numeric_guardrail", "RAG_ENABLE_NUMERIC_GUARDRAIL", numeric_guardrail),
        ("self_contained_followup", "RAG_SELF_CONTAINED_FOLLOWUP", self_contained_followup),
    ):
        previous_value = bool(previous_config.get(key, False))
        if previous_value != current:
            _fail(f"{path.name} was produced with {setting}={previous_value}, but it is now {current}; use another --tag.")
    return {r["id"]: r for r in previous.get("results", []) if not r.get("error")}


def estimate_llm_requests(items: List[RAGEvalItem], ragas: bool) -> int:
    """Rough request count: router + generation (multi-hop ~2 more), RAGAS ~5 judge calls per answerable."""
    pipeline = sum(4 if i.type == "multi_hop" else 2 for i in items)
    judge = 5 * sum(1 for i in items if i.type != "unanswerable") if ragas else 0
    return pipeline + judge


def openrouter_free_quota(base_url: str, api_key: Optional[str]) -> Optional[Dict[str, Any]]:
    """Today's free-model request quota for an OpenRouter key, or None for other providers/errors."""
    if "openrouter.ai" not in base_url or not api_key:
        return None
    try:
        response = httpx.get(
            f"{base_url.rstrip('/')}/key", headers={"Authorization": f"Bearer {api_key}"}, timeout=20
        )
        response.raise_for_status()
        return (response.json().get("data") or {}).get("free_model_daily_requests")
    except Exception:
        return None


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
        f"- **LLM**: `{cfg['llm_model']}`  |  **top_k**: {cfg['top_k']}  |  **reranking**: {cfg['enable_reranking']}  |  **compression**: {cfg.get('context_compression', False)}  |  **numeric guardrail**: {cfg.get('numeric_guardrail', False)}  |  **self-contained follow-up**: {cfg.get('self_contained_followup', False)}  |  **RAGAS**: {cfg['ragas_model'] or 'off'}",
        "",
        "## Behaviour",
        "",
        f"- False refusal rate (answerable questions refused): **{_pct(summary['false_refusal_rate'])}**",
        f"- Unsupported answer rate (unanswerable questions answered): **{_pct(summary['unsupported_answer_rate'])}**",
        f"- Errors: **{summary['errors']}**",
        f"- Answers flagged by the numeric guardrail: **{summary.get('numeric_guardrail_flags', 0)}**",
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
    parser.add_argument("--delay", type=float, default=3.0, help="Seconds to wait between questions (rate limits)")
    parser.add_argument("--resume", action="store_true", help="Skip questions already answered in this tag's report")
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

    report_path = args.output_dir / f"rag_eval_report_{args.tag}.json"
    previous = (
        load_previous_results(
            report_path,
            llm_client.model,
            context_compression=settings.RAG_ENABLE_CONTEXT_COMPRESSION,
            numeric_guardrail=settings.RAG_ENABLE_NUMERIC_GUARDRAIL,
            self_contained_followup=settings.RAG_SELF_CONTAINED_FOLLOWUP,
        )
        if args.resume
        else {}
    )
    selected = items
    items = [i for i in selected if i.id not in previous]
    if previous:
        print(f"Resuming: {len(previous)} questions already done, {len(items)} remaining.")

    needed = estimate_llm_requests(items, ragas=bool(ragas_scorer))
    quota = openrouter_free_quota(settings.LLM_BASE_URL, settings.LLM_API_KEY)
    if quota and llm_client.model.endswith(":free"):
        remaining = quota.get("remaining")
        print(f"OpenRouter free requests today: {quota.get('used')}/{quota.get('limit')} used, {remaining} left; "
              f"this run needs about {needed}.")
        if remaining is not None and remaining <= 0:
            _fail("No free requests left today. Run again with --resume after the daily reset.")
        if remaining is not None and remaining < needed:
            print("[WARNING] Not enough quota for the whole run: it will stop when the quota runs out; "
                  "continue later with --resume.")

    service = AgenticRAGService(llm_client=llm_client)
    # Load the embedding and reranker models before timing anything, so the first question's latency
    # does not include model loading (no LLM call is made here).
    service.hybrid_search_service.search_hybrid(HybridSearchRequest(query="khởi động", top_k=1))
    print(f"Evaluating {len(items)} questions with LLM '{llm_client.model}'...")
    started = time.perf_counter()
    new_results, stop_reason = run_items(service, items, chunks, ragas_scorer, delay_seconds=args.delay)
    by_id = {**previous, **{r["id"]: r for r in new_results}}
    results = [by_id[i.id] for i in selected if i.id in by_id]
    remaining_ids = [i.id for i in selected if i.id not in by_id]

    unresolved = [(r["id"], r["unresolved_anchors"]) for r in results if r.get("unresolved_anchors")]
    if unresolved:
        print(f"[WARNING] Evidence anchors matched no indexed chunk (check OCR text / anchors): {unresolved}")

    report = {
        "config": {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "git_commit": _git_commit(),
            "dataset": str(args.dataset),
            "dataset_version": dataset.version,
            "items_evaluated": len(results),
            "items_selected": len(selected),
            "llm_model": llm_client.model,
            "llm_base_url_is_local": llm_client._is_local_endpoint(),
            "top_k": settings.RAG_DEFAULT_TOP_K,
            "candidate_limit": settings.RAG_CANDIDATE_LIMIT,
            "enable_reranking": settings.RAG_ENABLE_RERANKING,
            "context_compression": settings.RAG_ENABLE_CONTEXT_COMPRESSION,
            "numeric_guardrail": settings.RAG_ENABLE_NUMERIC_GUARDRAIL,
            "self_contained_followup": settings.RAG_SELF_CONTAINED_FOLLOWUP,
            "max_evidence_chunks": settings.RAG_MAX_EVIDENCE_CHUNKS,
            "ragas_model": ragas_scorer.model if ragas_scorer else None,
            "wall_time_s": round(time.perf_counter() - started, 1),
            "complete": not remaining_ids,
            "stop_reason": stop_reason,
            "remaining_ids": remaining_ids,
        },
        "summary": aggregate_results(results),
        "results": results,
    }
    write_reports(report, args.output_dir, args.tag)
    if remaining_ids:
        print(f"[INCOMPLETE] {len(remaining_ids)} questions not evaluated yet. Continue later with: "
              f"python scripts/evaluate_rag.py --tag {args.tag} --resume"
              + (" --ragas" if ragas_scorer else ""))


if __name__ == "__main__":
    main()
