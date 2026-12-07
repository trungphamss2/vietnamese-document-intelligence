"""Model preloading at server start (M09): the first question must not wait ~70 s for model loading."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import warmup


@pytest.fixture
def recorded(monkeypatch):
    """Replace the real loaders: tests must never load BGE-M3 or the reranker."""
    calls = []
    monkeypatch.setattr(warmup, "get_embedding_service", lambda: calls.append("embedding"))
    monkeypatch.setattr(warmup, "get_reranker_service", lambda: calls.append("reranker"))
    monkeypatch.setattr(warmup, "get_vector_store", lambda: calls.append("qdrant"))
    monkeypatch.setattr(warmup, "get_bm25_service", lambda: calls.append("bm25"))
    return calls


def test_server_start_loads_the_query_models_in_the_background(monkeypatch, recorded):
    monkeypatch.setattr(settings, "PRELOAD_MODELS_ON_STARTUP", True)
    monkeypatch.setattr(settings, "RAG_ENABLE_RERANKING", True)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200  # the server answers while models load
        assert warmup.wait_for_preload(10)
    assert sorted(recorded) == ["bm25", "embedding", "qdrant", "reranker"]


def test_reranker_is_not_loaded_when_reranking_is_off(monkeypatch, recorded):
    monkeypatch.setattr(settings, "RAG_ENABLE_RERANKING", False)
    warmup.preload_models()
    assert sorted(recorded) == ["bm25", "embedding", "qdrant"]


def test_preloading_can_be_switched_off(monkeypatch, recorded):
    monkeypatch.setattr(settings, "PRELOAD_MODELS_ON_STARTUP", False)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    assert recorded == []


def test_a_model_that_fails_to_load_is_logged_and_the_server_keeps_running(monkeypatch, recorded, caplog):
    def broken():
        raise RuntimeError("CUDA out of memory")

    monkeypatch.setattr(warmup, "get_embedding_service", broken)
    monkeypatch.setattr(settings, "PRELOAD_MODELS_ON_STARTUP", True)
    with caplog.at_level(logging.ERROR, logger="app.services.warmup"):
        with TestClient(app) as client:
            assert warmup.wait_for_preload(10)
            assert client.get("/health").status_code == 200
    assert "CUDA out of memory" in caplog.text
    assert "bm25" in recorded  # the other components still loaded


def test_tests_run_with_preloading_off_by_default():
    assert settings.PRELOAD_MODELS_ON_STARTUP is False


def test_application_info_logs_are_not_dropped_under_uvicorn():
    # uvicorn configures only its own loggers: without this the preload and job messages never appear
    import logging

    assert logging.getLogger("app.services.warmup").isEnabledFor(logging.INFO)
