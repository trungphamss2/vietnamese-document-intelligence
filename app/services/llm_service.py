"""Configurable OpenAI-compatible LLM client for Vietnamese Agentic RAG (Milestone 05)."""

import json
import logging
import re
import threading
import time
from typing import Any, Dict, List, Optional, Protocol
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.core.exceptions import LLMClientError, LLMTimeoutError

logger = logging.getLogger(__name__)

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


class BaseLLMClient(Protocol):
    """Minimal protocol for synchronous LLM completion clients."""

    model: str

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format_json: bool = False,
    ) -> str:
        """Execute a chat completion request and return raw assistant text."""
        ...


def extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Parse a JSON object from raw LLM output, stripping markdown code fences if present."""
    if not raw_text or not isinstance(raw_text, str):
        raise LLMClientError("LLM returned empty response when JSON was expected.")

    stripped = raw_text.strip()
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fence_match = _JSON_FENCE_RE.search(stripped)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(stripped[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            raise LLMClientError(f"Failed to parse JSON object from LLM response: {exc}") from exc

    raise LLMClientError("LLM response did not contain a valid JSON object.")


class OpenAICompatibleLLMClient:
    """HTTPX-based client compatible with OpenAI and local vLLM Chat Completions APIs."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = (base_url or settings.LLM_BASE_URL).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.LLM_API_KEY
        self.model = model or settings.LLM_MODEL
        self.temperature = settings.LLM_TEMPERATURE if temperature is None else temperature
        self.max_tokens = settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens
        self.timeout_seconds = settings.LLM_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
        self.max_retries = settings.LLM_MAX_RETRIES if max_retries is None else max_retries
        self._external_client = http_client

    def _is_local_endpoint(self) -> bool:
        parsed = urlparse(self.base_url)
        return (parsed.hostname or "").lower() in _LOCAL_HOSTS

    def _build_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key and self.api_key.strip():
            headers["Authorization"] = f"Bearer {self.api_key.strip()}"
        elif not self._is_local_endpoint():
            raise LLMClientError(
                "LLM_API_KEY is not configured for remote OpenAI-compatible endpoint. "
                "Set LLM_API_KEY in .env or target a local vLLM endpoint."
            )
        return headers

    def _endpoint_url(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format_json: bool = False,
    ) -> str:
        """Send a chat completion request with controlled retries and timeout handling."""
        headers = self._build_headers()
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
        }
        if response_format_json:
            payload["response_format"] = {"type": "json_object"}

        url = self._endpoint_url()
        attempts = max(1, self.max_retries + 1)
        last_error: Optional[Exception] = None

        for attempt in range(1, attempts + 1):
            try:
                if self._external_client is not None:
                    response = self._external_client.post(
                        url,
                        headers=headers,
                        json=payload,
                        timeout=self.timeout_seconds,
                    )
                else:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        response = client.post(url, headers=headers, json=payload)

                if response.status_code in {429, 500, 502, 503, 504} and attempt < attempts:
                    logger.warning(
                        "LLM transient HTTP %s on attempt %d/%d; retrying.",
                        response.status_code,
                        attempt,
                        attempts,
                    )
                    time.sleep(min(0.5 * attempt, 2.0))
                    continue

                if response.status_code >= 400:
                    # Fallback if local vLLM/server rejects response_format=json_object
                    if response_format_json and response.status_code == 400 and "response_format" in payload:
                        payload.pop("response_format", None)
                        if attempt < attempts:
                            continue
                    raise LLMClientError(
                        f"LLM provider returned HTTP {response.status_code} from {self.base_url}."
                    )

                data = response.json()
                choices = data.get("choices") or []
                if not choices:
                    raise LLMClientError("LLM provider returned empty choices list.")
                content = (choices[0].get("message") or {}).get("content")
                if not content or not isinstance(content, str):
                    raise LLMClientError("LLM provider returned empty message content.")
                return content

            except httpx.TimeoutException as exc:
                last_error = exc
                logger.warning("LLM request timed out on attempt %d/%d.", attempt, attempts)
                if attempt == attempts:
                    raise LLMTimeoutError(
                        f"LLM request timed out after {self.timeout_seconds}s."
                    ) from exc
            except httpx.HTTPError as exc:
                last_error = exc
                logger.warning("LLM transport error on attempt %d/%d: %s", attempt, attempts, type(exc).__name__)
                if attempt == attempts:
                    raise LLMClientError(f"LLM transport failure: {exc}") from exc
            except LLMClientError:
                raise
            except Exception as exc:
                raise LLMClientError(f"Unexpected LLM client failure: {exc}") from exc

        raise LLMClientError(f"LLM request failed after {attempts} attempts: {last_error}")


_LLM_SINGLETON: Optional[OpenAICompatibleLLMClient] = None
_LLM_LOCK = threading.Lock()


def get_llm_client() -> OpenAICompatibleLLMClient:
    """Dependency provider returning configured OpenAI-compatible LLM client."""
    global _LLM_SINGLETON
    if _LLM_SINGLETON is None:
        with _LLM_LOCK:
            if _LLM_SINGLETON is None:
                _LLM_SINGLETON = OpenAICompatibleLLMClient()
    return _LLM_SINGLETON
