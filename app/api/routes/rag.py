"""API endpoints for Milestone 05 Agentic RAG Question Answering."""

import json
import logging
import queue
import threading
from typing import Any, Dict, Iterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.core.exceptions import AgenticRAGError, LLMClientError, LLMTimeoutError
from app.schemas.rag import RAGQueryRequest, RAGQueryResponse
from app.services.agentic_rag_service import AgenticRAGService, get_agentic_rag_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Agentic RAG"])

# A comment line is sent when no event came for this long, so proxies (Cloudflare Tunnel) see a live stream
_KEEPALIVE_SECONDS = 15.0
_END = object()


def _require_query(request: RAGQueryRequest) -> None:
    if not request.query or not request.query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query cannot be empty or blank.",
        )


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
    _require_query(request)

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


def _sse(event: str, data: Dict[str, Any]) -> str:
    # json.dumps escapes newlines, so the data always fits on one "data:" line
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post(
    "/rag/query/stream",
    status_code=status.HTTP_200_OK,
    summary="Agentic RAG query streamed as Server-Sent Events",
    description=(
        "Same request and final answer as POST /rag/query, sent as a text/event-stream: a `start` event at once, "
        "one event per workflow step (route, retrieve, evidence, generate, validate), `answer_delta` events with "
        "the answer text while it is generated, then `result` (the /rag/query response body) or `error` "
        "(`status_code` and `detail`, the status /rag/query would have answered). 404 when RAG_STREAMING_ENABLED "
        "is off."
    ),
    response_class=StreamingResponse,
    responses={
        200: {"description": "Event stream", "content": {"text/event-stream": {}}},
        400: {"description": "Empty or blank query"},
        404: {"description": "Streaming disabled (RAG_STREAMING_ENABLED=false)"},
    },
)
def rag_query_stream(
    request: RAGQueryRequest,
    rag_service: AgenticRAGService = Depends(get_agentic_rag_service),
) -> StreamingResponse:
    """Stream the Agentic RAG workflow of one question.

    The query runs in its own thread and hands its events over through a queue. If the client goes away, the
    stream stops being read but the running query finishes on its own (an LLM call cannot be interrupted).
    """
    if not settings.RAG_STREAMING_ENABLED:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    _require_query(request)

    events: "queue.Queue[Any]" = queue.Queue()

    def run_query() -> None:
        try:
            response = rag_service.answer_query(request, on_event=lambda name, data: events.put((name, data)))
            events.put(("result", response.model_dump(mode="json")))
        except LLMTimeoutError as exc:
            events.put(("error", {"status_code": status.HTTP_504_GATEWAY_TIMEOUT, "detail": exc.message}))
        except LLMClientError as exc:
            events.put(("error", {"status_code": status.HTTP_502_BAD_GATEWAY, "detail": exc.message}))
        except AgenticRAGError as exc:
            events.put(("error", {"status_code": status.HTTP_500_INTERNAL_SERVER_ERROR, "detail": exc.message}))
        except Exception:  # noqa: BLE001 - reported to the client without internals, logged in full
            logger.exception("Unexpected failure in streamed RAG query.")
            events.put(("error", {"status_code": status.HTTP_500_INTERNAL_SERVER_ERROR, "detail": "Internal server error."}))
        finally:
            events.put(_END)

    def stream() -> Iterator[str]:
        threading.Thread(target=run_query, name="rag-query-stream", daemon=True).start()
        yield _sse("start", {"query": request.query.strip()})
        while True:
            try:
                item = events.get(timeout=_KEEPALIVE_SECONDS)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if item is _END:
                return
            yield _sse(*item)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
