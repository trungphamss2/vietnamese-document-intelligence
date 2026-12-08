"""Progress events of one Agentic RAG request, for the streamed endpoint (POST /rag/query/stream).

The compiled LangGraph and the LLM client are shared by concurrent requests, so the listener of the current
request lives in a ContextVar (like the LLM usage tracker) instead of on those objects. Without a listener,
``emit_rag_event`` does nothing and the workflow behaves exactly as the blocking ``/rag/query``.

Events (name: data):
  route:        {"route": "simple" | "multi_hop", "sub_queries": [...]}
  retrieve:     {"iteration": n, "queries": [{"query": ..., "chunks": n}], "total_chunks": n}
  evidence:     {"chunks": n, "documents": [filename, ...]}
  generate:     {}                      an answer generation starts; text streamed before it is void
  answer_delta: {"text": ...}           the next piece of the answer while it is generated
  validate:     {"outcome": ..., ...}   ok | unsupported_numbers | retry_citations | retry_numbers | follow_up | rejected
"""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Dict, Iterator, Optional

logger = logging.getLogger(__name__)

RAGEventListener = Callable[[str, Dict[str, Any]], None]

_LISTENER: ContextVar[Optional[RAGEventListener]] = ContextVar("rag_event_listener", default=None)


@contextmanager
def listen_rag_events(listener: Optional[RAGEventListener]) -> Iterator[None]:
    """Send the events emitted inside this block (this thread / context) to ``listener``."""
    token = _LISTENER.set(listener)
    try:
        yield
    finally:
        _LISTENER.reset(token)


def rag_events_active() -> bool:
    return _LISTENER.get() is not None


def emit_rag_event(event: str, data: Optional[Dict[str, Any]] = None) -> None:
    """Report a step to the current request's listener; a failing listener never breaks the answer."""
    listener = _LISTENER.get()
    if listener is None:
        return
    try:
        listener(event, dict(data or {}))
    except Exception:  # noqa: BLE001 - progress reporting is best effort
        logger.exception("RAG progress listener failed on event %r.", event)
