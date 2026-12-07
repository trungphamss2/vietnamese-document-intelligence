"""Shared test configuration.

Tests must never use the developer's real LLM credentials from .env: a test that accidentally reaches
the real provider would spend quota (and send data out). With the key removed, any such call fails fast
with LLMClientError instead of making a network request.
"""

import os

import pytest

from app.core.config import settings
from app.services import llm_service


@pytest.fixture(autouse=True, scope="session")
def _isolated_server_settings(tmp_path_factory):
    # IndexJobManager() persists jobs to INDEX_JOB_STORE_PATH; tests must not write data/index_jobs.sqlite3
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "INDEX_JOB_STORE_PATH", str(tmp_path_factory.mktemp("jobs") / "index_jobs.sqlite3"))
        # `with TestClient(app)` runs the app startup: never load the real models from a test
        mp.setattr(settings, "PRELOAD_MODELS_ON_STARTUP", False)
        yield


def _needs_model_weights(*args, **kwargs):
    pytest.skip("needs model weights (VIETDOC_TESTS_WITHOUT_MODELS=1)")


@pytest.fixture(autouse=True, scope="session")
def _optionally_without_model_weights():
    # CI (and any machine without the ~5 GB of BGE-M3, reranker and PaddleOCR weights) sets
    # VIETDOC_TESTS_WITHOUT_MODELS=1: a test that would load a real model is skipped instead of downloading it.
    if os.environ.get("VIETDOC_TESTS_WITHOUT_MODELS") != "1":
        yield
        return
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("sentence_transformers.SentenceTransformer", _needs_model_weights)
        mp.setattr("sentence_transformers.CrossEncoder", _needs_model_weights)
        mp.setattr("paddleocr.PaddleOCR", _needs_model_weights)
        yield


@pytest.fixture(autouse=True, scope="session")
def _no_real_llm_credentials():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "LLM_API_KEY", None)
        mp.setattr(llm_service, "_LLM_SINGLETON", None)
        yield
