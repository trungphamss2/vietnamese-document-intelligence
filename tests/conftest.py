"""Shared test configuration.

Tests must never use the developer's real LLM credentials from .env: a test that accidentally reaches
the real provider would spend quota (and send data out). With the key removed, any such call fails fast
with LLMClientError instead of making a network request.
"""

import pytest

from app.core.config import settings
from app.services import llm_service


@pytest.fixture(autouse=True, scope="session")
def _no_real_llm_credentials():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "LLM_API_KEY", None)
        mp.setattr(llm_service, "_LLM_SINGLETON", None)
        yield
