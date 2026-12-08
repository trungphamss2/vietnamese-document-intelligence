"""High-level Agentic RAG service decoupled from FastAPI routing (Milestone 05)."""

import logging
import time
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings
from app.core.exceptions import AgenticRAGError, LLMClientError
from app.schemas.rag import (
    RAGCitation,
    RAGExecutionMetadata,
    RAGQueryRequest,
    RAGQueryResponse,
)
from app.services.agentic_rag_graph import AgenticRAGState, build_agentic_rag_graph
from app.services.context_compressor import ContextCompressor, get_context_compressor
from app.services.hybrid_search_service import HybridSearchService, get_hybrid_search_service
from app.services.llm_service import (
    BaseLLMClient,
    UsageCountingLLMClient,
    get_llm_client,
    track_llm_usage,
)
from app.services.rag_events import RAGEventListener, listen_rag_events
from app.services.rag_tools import create_hybrid_search_tool

logger = logging.getLogger(__name__)


class AgenticRAGService:
    """Coordinates LangGraph Agentic RAG workflow using M04 HybridSearchService and configured LLM."""

    def __init__(
        self,
        llm_client: Optional[BaseLLMClient] = None,
        hybrid_search_service: Optional[HybridSearchService] = None,
        context_compressor: Optional[ContextCompressor] = None,
    ) -> None:
        self._llm_client = llm_client
        self._hybrid_search_service = hybrid_search_service
        # None means "use settings": a compressor is built only when RAG_ENABLE_CONTEXT_COMPRESSION is on.
        self._context_compressor = context_compressor
        self._compiled_graph = None

    @property
    def llm_client(self) -> BaseLLMClient:
        if self._llm_client is None:
            self._llm_client = get_llm_client()
        return self._llm_client

    @property
    def hybrid_search_service(self) -> HybridSearchService:
        if self._hybrid_search_service is None:
            self._hybrid_search_service = get_hybrid_search_service()
        return self._hybrid_search_service

    def _get_graph(self):
        if self._compiled_graph is None:
            hybrid_tool = create_hybrid_search_tool(self.hybrid_search_service)
            self._compiled_graph = build_agentic_rag_graph(
                llm_client=UsageCountingLLMClient(self.llm_client),
                hybrid_search_tool=hybrid_tool,
                context_compressor=self._context_compressor or get_context_compressor(),
            )
        return self._compiled_graph

    def answer_query(
        self, request: RAGQueryRequest, on_event: Optional[RAGEventListener] = None
    ) -> RAGQueryResponse:
        """Execute Agentic RAG workflow for a user query and return grounded answer + citations.

        ``on_event(name, data)`` receives each workflow step as it happens (see ``app/services/rag_events.py``),
        and the answer text while it is generated; it is called from the thread running the query.
        """
        response, _ = self.answer_query_with_evidence(request, on_event=on_event)
        return response

    def answer_query_with_evidence(
        self, request: RAGQueryRequest, on_event: Optional[RAGEventListener] = None
    ) -> Tuple[RAGQueryResponse, List[Dict[str, Any]]]:
        """Like ``answer_query``, but also return the full evidence chunks the answer was generated from.

        The API response only carries short citation excerpts; evaluation (e.g. RAGAS faithfulness and
        context recall) needs the complete retrieved contexts.
        """
        clean_query = (request.query or "").strip()
        if not clean_query:
            raise AgenticRAGError("Query cannot be empty.")

        start_time = time.perf_counter()
        max_iterations = request.max_iterations or settings.RAG_MAX_HOP_ITERATIONS

        initial_state: AgenticRAGState = {
            "original_query": clean_query,
            "document_id": request.document_id,
            "top_k": request.top_k or settings.RAG_DEFAULT_TOP_K,
            "candidate_limit": request.candidate_limit or settings.RAG_CANDIDATE_LIMIT,
            "enable_reranking": (
                settings.RAG_ENABLE_RERANKING if request.enable_reranking is None else request.enable_reranking
            ),
            "max_iterations": max_iterations,
            "max_tool_calls": settings.RAG_MAX_TOOL_CALLS,
            "max_sub_queries": settings.RAG_MAX_SUB_QUERIES,
            "max_evidence_chunks": settings.RAG_MAX_EVIDENCE_CHUNKS,
            "numeric_guardrail": settings.RAG_ENABLE_NUMERIC_GUARDRAIL,
            "self_contained_followup": settings.RAG_SELF_CONTAINED_FOLLOWUP,
            "unsupported_numbers": None,
            "route": "simple",
            "sub_queries": [],
            "pending_queries": [],
            "executed_queries": [],
            "raw_results": [],
            "evidence_chunks": [],
            "evidence_chars": None,
            "compressed_evidence_chars": None,
            "answer": "",
            "citations": [],
            "cited_chunk_ids": [],
            "insufficient_evidence": False,
            "missing_query": None,
            "validation_passed": False,
            "validation_feedback": "",
            "generation_retries": 0,
            "retry_action": "finalize",
            "iterations": 0,
            "tool_calls": 0,
        }

        try:
            graph = self._get_graph()
            with track_llm_usage() as usage, listen_rag_events(on_event):
                final_state = graph.invoke(initial_state, config={"recursion_limit": 20})
        except LLMClientError:
            raise
        except AgenticRAGError:
            raise
        except Exception as exc:
            logger.exception("Unexpected failure inside LangGraph Agentic RAG workflow.")
            raise AgenticRAGError(f"Agentic RAG workflow failed: {exc}") from exc

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        citations = [RAGCitation(**c) for c in (final_state.get("citations") or [])]
        insufficient = bool(final_state.get("insufficient_evidence", False))

        metadata = RAGExecutionMetadata(
            route=final_state.get("route", "simple"),
            sub_queries=list(final_state.get("executed_queries") or final_state.get("sub_queries") or []),
            iterations=int(final_state.get("iterations", 0)),
            tool_calls=int(final_state.get("tool_calls", 0)),
            total_retrieved_chunks=len(final_state.get("raw_results") or []),
            unique_evidence_chunks=len(final_state.get("evidence_chunks") or []),
            model=getattr(self.llm_client, "model", settings.LLM_MODEL),
            insufficient_evidence=insufficient,
            validation_passed=bool(final_state.get("validation_passed", False)),
            execution_time_ms=duration_ms,
            evidence_chars=final_state.get("evidence_chars"),
            compressed_evidence_chars=final_state.get("compressed_evidence_chars"),
            unsupported_numbers=final_state.get("unsupported_numbers"),
            **usage.as_metadata(),
        )

        response = RAGQueryResponse(
            query=clean_query,
            answer=final_state.get("answer", ""),
            citations=citations,
            insufficient_evidence=insufficient,
            status="insufficient_evidence" if insufficient else "answered",
            metadata=metadata,
        )
        return response, list(final_state.get("evidence_chunks") or [])


@lru_cache(maxsize=1)
def get_agentic_rag_service() -> AgenticRAGService:
    """FastAPI dependency provider: one shared service, so the compiled LangGraph is built only once."""
    return AgenticRAGService()
