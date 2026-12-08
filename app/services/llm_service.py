"""Configurable OpenAI-compatible LLM client for Vietnamese Agentic RAG (Milestone 05)."""

import json
import logging
import re
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional, Protocol
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.core.exceptions import LLMClientError, LLMRateLimitError, LLMTimeoutError

logger = logging.getLogger(__name__)

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
# 429 messages naming a daily quota: retrying within seconds cannot succeed (e.g. OpenRouter
# "free-models-per-day"); per-minute limits are retried instead.
_QUOTA_EXHAUSTED_RE = re.compile(r"per[-_ ]?day|daily", re.IGNORECASE)
_MAX_RETRY_AFTER_SECONDS = 60.0


def _provider_error_detail(response: httpx.Response) -> str:
    """Short provider error message from an error response (never includes request headers)."""
    try:
        body = response.json()
    except ValueError:
        return response.text.strip()[:300]
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        message = str(error.get("message") or "")
        raw = (error.get("metadata") or {}).get("raw") if isinstance(error.get("metadata"), dict) else None
        if raw:
            message = f"{message} ({raw})"
        return message.strip()[:300]
    return str(error or body)[:300]


def _retry_after_seconds(response: httpx.Response) -> Optional[float]:
    """Seconds requested by a Retry-After header, capped; None when absent or not a number."""
    value = response.headers.get("Retry-After")
    try:
        return min(max(float(value), 0.0), _MAX_RETRY_AFTER_SECONDS) if value is not None else None
    except ValueError:
        return None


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


@dataclass
class LLMUsage:
    """LLM calls and provider-reported token usage accumulated over one tracked scope (one request)."""

    llm_calls: int = 0
    usage_reports: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def as_metadata(self) -> Dict[str, Optional[int]]:
        """Token fields are None when no call reported usage, so 'unknown' is never shown as 0."""
        reported = self.usage_reports > 0
        return {
            "llm_calls": self.llm_calls,
            "prompt_tokens": self.prompt_tokens if reported else None,
            "completion_tokens": self.completion_tokens if reported else None,
            "total_tokens": self.total_tokens if reported else None,
        }


# The LLM client is a process-wide singleton shared by concurrent requests, so usage is tracked per
# execution context rather than on the client instance.
_ACTIVE_USAGE: ContextVar[Optional[LLMUsage]] = ContextVar("llm_usage", default=None)


@contextmanager
def track_llm_usage() -> Iterator[LLMUsage]:
    """Collect LLM calls and token usage made inside this block (in this thread / context)."""
    usage = LLMUsage()
    token = _ACTIVE_USAGE.set(usage)
    try:
        yield usage
    finally:
        _ACTIVE_USAGE.reset(token)


def record_llm_call() -> None:
    """Count one completed chat completion in the active tracker, if any."""
    usage = _ACTIVE_USAGE.get()
    if usage is not None:
        usage.llm_calls += 1


def record_token_usage(usage_block: Any) -> None:
    """Add an OpenAI-style ``usage`` block to the active tracker; ignore missing or malformed blocks."""
    usage = _ACTIVE_USAGE.get()
    if usage is None or not isinstance(usage_block, dict):
        return
    try:
        prompt = int(usage_block.get("prompt_tokens") or 0)
        completion = int(usage_block.get("completion_tokens") or 0)
        total = int(usage_block.get("total_tokens") or (prompt + completion))
    except (TypeError, ValueError):
        return
    usage.usage_reports += 1
    usage.prompt_tokens += prompt
    usage.completion_tokens += completion
    usage.total_tokens += total


class UsageCountingLLMClient:
    """Wrap any BaseLLMClient so every completed call is counted in the active usage tracker.

    The wrapper offers ``chat_completion_stream`` only when the wrapped client does, so callers can keep
    testing ``hasattr(client, "chat_completion_stream")``.
    """

    def __init__(self, inner: BaseLLMClient) -> None:
        self._inner = inner
        self.model = getattr(inner, "model", settings.LLM_MODEL)
        if hasattr(inner, "chat_completion_stream"):
            self.chat_completion_stream = self._counted_stream

    def _counted_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format_json: bool = False,
    ) -> Iterator[str]:
        yield from self._inner.chat_completion_stream(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format_json=response_format_json,
        )
        record_llm_call()  # counted once the stream completed, like a completed plain call

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format_json: bool = False,
    ) -> str:
        result = self._inner.chat_completion(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format_json=response_format_json,
        )
        record_llm_call()
        return result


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


_ANSWER_KEY_RE = re.compile(r'"answer"\s*:\s*"')
_SIMPLE_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


class AnswerFieldExtractor:
    """Decode the string value of the ``"answer"`` key while a JSON object is still arriving in pieces.

    The answer generation returns ``{"answer": ..., "cited_chunk_ids": ...}``; feeding each streamed piece
    returns the newly decoded answer text, so it can be shown before the object is complete. Escapes
    (including ``\\uXXXX`` and surrogate pairs) split across pieces are handled. Text after the closing
    quote, and every other key, is ignored. The full object is still parsed normally at the end.
    """

    def __init__(self) -> None:
        self._seek = ""  # text received before the "answer" key was found
        self._inside = False
        self._done = False
        self._escape = ""  # an escape sequence not complete yet, e.g. "\\u00"
        self._high_surrogate: Optional[int] = None

    def feed(self, piece: str) -> str:
        if self._done or not piece:
            return ""
        if not self._inside:
            self._seek += piece
            match = _ANSWER_KEY_RE.search(self._seek)
            if not match:
                return ""
            self._inside = True
            piece = self._seek[match.end():]
            self._seek = ""
        out: List[str] = []
        for char in piece:
            if self._done:
                break
            if self._escape:
                self._escape += char
                self._finish_escape(out)
            elif char == "\\":
                self._escape = "\\"
            elif char == '"':
                self._done = True
            else:
                out.append(char)
        return "".join(out)

    def _finish_escape(self, out: List[str]) -> None:
        sequence = self._escape
        if sequence[1] != "u":
            out.append(_SIMPLE_ESCAPES.get(sequence[1], sequence[1]))
            self._escape = ""
            return
        if len(sequence) < 6:
            return  # wait for the four hex digits
        self._escape = ""
        try:
            code = int(sequence[2:6], 16)
        except ValueError:
            return
        if 0xD800 <= code <= 0xDBFF:
            self._high_surrogate = code
        elif 0xDC00 <= code <= 0xDFFF and self._high_surrogate is not None:
            out.append(chr(0x10000 + ((self._high_surrogate - 0xD800) << 10) + (code - 0xDC00)))
            self._high_surrogate = None
        else:
            out.append(chr(code))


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

    def check_configuration(self) -> None:
        """Raise LLMClientError when a remote endpoint has no API key (no network call is made)."""
        self._build_headers()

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

                if response.status_code == 429:
                    detail = _provider_error_detail(response)
                    if _QUOTA_EXHAUSTED_RE.search(detail):
                        raise LLMRateLimitError(
                            f"LLM provider quota exhausted (HTTP 429): {detail}", quota_exhausted=True
                        )
                    if attempt < attempts:
                        wait = _retry_after_seconds(response)
                        wait = min(5.0 * attempt, 30.0) if wait is None else wait
                        logger.warning(
                            "LLM rate limited (HTTP 429) on attempt %d/%d; waiting %.1fs.", attempt, attempts, wait
                        )
                        time.sleep(wait)
                        continue
                    raise LLMRateLimitError(
                        f"LLM provider rate limit (HTTP 429) persisted after {attempts} attempts: {detail}"
                    )

                if response.status_code in {500, 502, 503, 504} and attempt < attempts:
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
                    detail = _provider_error_detail(response)
                    raise LLMClientError(
                        f"LLM provider returned HTTP {response.status_code} from {self.base_url}"
                        + (f": {detail}" if detail else ".")
                    )

                data = response.json()
                choices = data.get("choices") or []
                if not choices:
                    raise LLMClientError("LLM provider returned empty choices list.")
                message = choices[0].get("message") or {}
                content = message.get("content")
                if not content or not isinstance(content, str):
                    finish_reason = choices[0].get("finish_reason")
                    hint = ""
                    if finish_reason == "length":
                        hint = (
                            " The token limit was reached before any answer was produced"
                            + (" (the model spent it on reasoning)" if message.get("reasoning") else "")
                            + "; increase LLM_MAX_TOKENS."
                        )
                    raise LLMClientError(
                        f"LLM provider returned empty message content (finish_reason={finish_reason}).{hint}"
                    )
                record_token_usage(data.get("usage"))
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

    def chat_completion_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format_json: bool = False,
    ) -> Iterator[str]:
        """Stream a chat completion (``stream: true``) and yield the content pieces as they arrive.

        One attempt, no retries: callers fall back to ``chat_completion`` (which retries) when this fails
        before any content. The timeout applies between pieces, not to the whole answer. Usage reported in
        the final chunk (``stream_options.include_usage``) is recorded like for a plain call.
        """
        headers = self._build_headers()
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if response_format_json:
            payload["response_format"] = {"type": "json_object"}

        own_client = self._external_client is None
        http = httpx.Client(timeout=self.timeout_seconds) if own_client else self._external_client
        try:
            with http.stream("POST", self._endpoint_url(), headers=headers, json=payload, timeout=self.timeout_seconds) as response:
                if response.status_code >= 400:
                    response.read()
                    detail = _provider_error_detail(response)
                    if response.status_code == 429:
                        raise LLMRateLimitError(
                            f"LLM provider rate limit (HTTP 429): {detail}",
                            quota_exhausted=bool(_QUOTA_EXHAUSTED_RE.search(detail)),
                        )
                    raise LLMClientError(
                        f"LLM provider returned HTTP {response.status_code} for a streamed request"
                        + (f": {detail}" if detail else ".")
                    )
                produced = False
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue  # blank separators and ": keep-alive" comments
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    if not isinstance(chunk, dict):
                        continue
                    if chunk.get("error"):
                        error = chunk["error"]
                        message = error.get("message") if isinstance(error, dict) else error
                        raise LLMClientError(f"LLM provider error during streaming: {str(message)[:300]}")
                    if chunk.get("usage"):
                        record_token_usage(chunk["usage"])
                    for choice in chunk.get("choices") or []:
                        content = (choice.get("delta") or {}).get("content")
                        if isinstance(content, str) and content:
                            produced = True
                            yield content
                if not produced:
                    raise LLMClientError("LLM provider streamed no message content.")
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError(f"LLM stream stalled for more than {self.timeout_seconds}s.") from exc
        except httpx.HTTPError as exc:
            raise LLMClientError(f"LLM transport failure: {exc}") from exc
        finally:
            if own_client:
                http.close()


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
