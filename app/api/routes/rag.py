"""API endpoints for Milestone 05 Agentic RAG Question Answering."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.exceptions import AgenticRAGError, LLMClientError, LLMTimeoutError
from app.schemas.rag import RAGQueryRequest, RAGQueryResponse
from app.services.agentic_rag_service import AgenticRAGService, get_agentic_rag_service

router = APIRouter(tags=["Agentic RAG"])


@router.post(
    "/rag/query",
    response_model=RAGQueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Agentic RAG query with LangGraph multi-hop retrieval",
    description=(
        "Routes and optionally decomposes a Vietnamese or English question, executes M04 Hybrid Search "
        "via LangGraph tools, aggregates deduplicated evidence, and generates a grounded answer with citations."
    ),
    responses={
        200: {"description": "Grounded answer or explicit insufficient-evidence response", "model": RAGQueryResponse},
        400: {"description": "Empty or blank query"},
        502: {"description": "Upstream LLM provider failure"},
        504: {"description": "Upstream LLM request timed out"},
    },
)
def rag_query(
    request: RAGQueryRequest,
    rag_service: AgenticRAGService = Depends(get_agentic_rag_service),
) -> RAGQueryResponse:
    """Execute the Milestone 05 Agentic RAG workflow for a user query.

    Declared as a plain ``def`` so FastAPI runs it in a worker thread: retrieval, reranking and the
    synchronous LLM call are blocking and must not stall the event loop.
    """
    if not request.query or not request.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query cannot be empty or blank.",
        )

    try:
        return rag_service.answer_query(request)
    except LLMTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=exc.message,
        )
    except LLMClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=exc.message,
        )
    except AgenticRAGError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=exc.message,
        )
