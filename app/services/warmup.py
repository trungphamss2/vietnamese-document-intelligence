"""Load the models of the question path when the server starts (Milestone 09).

The services create their models on first use, so without this the first question after a start waits
~70 s for BGE-M3 and the reranker, long enough to look broken and close to Cloudflare's ~100 s limit.
Loading runs in a background thread: the server answers at once (/health, the web UI) and a request that
arrives meanwhile simply waits on the service's own singleton lock. A component that fails to load is
logged, not fatal: the first request that needs it tries again and reports the error as usual.
"""

import logging
import threading
import time
from typing import Optional

from app.core.config import settings
from app.services.bm25_service import get_bm25_service
from app.services.embedding_service import get_embedding_service
from app.services.reranker_service import get_reranker_service
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)

_PRELOAD_THREAD: Optional[threading.Thread] = None


def preload_models() -> None:
    """Create the singletons a question needs; log each failure and keep going."""
    components = [("embedding", get_embedding_service), ("Qdrant", get_vector_store), ("BM25", get_bm25_service)]
    if settings.RAG_ENABLE_RERANKING:
        components.append(("reranker", get_reranker_service))
    started = time.perf_counter()
    for name, load in components:
        try:
            load()
        except Exception as exc:  # a broken component must not stop the server
            logger.error("Preloading %s failed: %s", name, exc)
    logger.info("Model preloading finished in %.1f s", time.perf_counter() - started)


def start_background_preload() -> threading.Thread:
    global _PRELOAD_THREAD
    _PRELOAD_THREAD = threading.Thread(target=preload_models, name="model-preload", daemon=True)
    _PRELOAD_THREAD.start()
    return _PRELOAD_THREAD


def wait_for_preload(timeout: Optional[float] = None) -> bool:
    """Block until the background preload has finished (tests, scripts); True when it has."""
    thread = _PRELOAD_THREAD
    if thread is None:
        return True
    thread.join(timeout)
    return not thread.is_alive()
