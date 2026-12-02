"""LangGraph-compatible retrieval tool wrapping M04 HybridSearchService (Milestone 05)."""

import logging
from typing import Any, Dict, List, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app.schemas.chunk import HybridSearchRequest
from app.services.hybrid_search_service import HybridSearchService

logger = logging.getLogger(__name__)


class HybridSearchToolInput(BaseModel):
    """Input schema exposed to LangGraph agents for hybrid document retrieval."""

    query: str = Field(..., description="Sub-query or keyword phrase in Vietnamese or English")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of chunks to return")
    candidate_limit: int = Field(
        default=20,
        ge=2,
        le=100,
        description="Candidates fetched from dense and sparse retrievers prior to fusion",
    )
    document_id: Optional[str] = Field(
        default=None,
        description="Optional document_id filter restricting search scope",
    )
    enable_reranking: bool = Field(
        default=True,
        description="Whether to apply Cross-Encoder reranking on fused candidates",
    )


def create_hybrid_search_tool(hybrid_search_service: HybridSearchService) -> StructuredTool:
    """Expose the existing M04 HybridSearchService as a LangGraph StructuredTool."""

    def _run_hybrid_search(
        query: str,
        top_k: int = 5,
        candidate_limit: int = 20,
        document_id: Optional[str] = None,
        enable_reranking: bool = True,
    ) -> List[Dict[str, Any]]:
        clean_query = (query or "").strip()
        if not clean_query:
            return []

        request = HybridSearchRequest(
            query=clean_query,
            top_k=top_k,
            candidate_limit=candidate_limit,
            document_id=document_id,
            enable_reranking=enable_reranking,
        )
        response = hybrid_search_service.search_hybrid(request)
        serialized_chunks: List[Dict[str, Any]] = []
        for item in response.results:
            serialized_chunks.append(
                {
                    "chunk_id": item.chunk_id,
                    "document_id": item.document_id,
                    "filename": item.filename,
                    "page": item.page,
                    "content_type": item.content_type,
                    "text": item.text,
                    "score": float(item.score),
                    "rrf_score": float(item.rrf_score),
                    "rerank_score": item.rerank_score,
                    "dense_rank": item.dense_rank,
                    "sparse_rank": item.sparse_rank,
                    "metadata": dict(item.metadata or {}),
                    "matched_sub_query": clean_query,
                }
            )
        logger.debug(
            "hybrid_document_search tool returned %d chunks for query=%r",
            len(serialized_chunks),
            clean_query,
        )
        return serialized_chunks

    return StructuredTool.from_function(
        func=_run_hybrid_search,
        name="hybrid_document_search",
        description=(
            "Search indexed Vietnamese business/technical documents using M04 Hybrid Search "
            "(BGE-M3 dense + BM25 sparse + RRF + Cross-Encoder reranking). "
            "Returns ranked chunks with chunk_id, document_id, filename, page, and score."
        ),
        args_schema=HybridSearchToolInput,
    )
