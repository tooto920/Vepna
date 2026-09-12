"""OpenAI-compatible chat-completions engine.

One implementation covers every OpenAI-shaped provider, so switching between
them is configuration, not code (AI-AND-RAG §2):

======================  =============================================  ==========
Provider                Base URL                                       Auth
======================  =============================================  ==========
OpenRouter (dev)        https://openrouter.ai/api/v1                   Bearer key
Ollama (pilot)          http://localhost:11434/v1                      optional
vLLM / LiteLLM (scale)  https://<gpu-node>/v1                          optional
======================  =============================================  ==========

Security rules enforced here:
- The API key lives in a ``SecretStr`` sourced from settings/environment; it is
  attached to requests at call time and is never logged, repr'd, or embedded in
  exception messages.
- Provider diagnostics log status codes and error *class names* only — never
  response bodies or headers (they may echo prompt material).
- Failures map to :class:`AiUnavailableError` / :class:`AiRateLimitedError`
  through the resilience layer; a dead provider degrades AI features only.
"""

import asyncio
import json
import math
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import httpx
from pydantic import SecretStr

from vepna.ai.base import InferenceEngine  # noqa: F401 — re-exported contract
from vepna.ai.resilience import (
    RETRYABLE_STATUS_CODES,
    CircuitBreaker,
    PermanentProviderError,
    RetryPolicy,
    TransientProviderError,
    execute_with_retries,
)
from vepna.ai.types import (
    ChatMessage,
    ChatParams,
    ChatResult,
    EngineHealth,
    TokenCallback,
    Usage,
    validate_messages,
)
from vepna.logging import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT_S = 60.0
_HEALTH_TIMEOUT_S = 10.0
_MAX_RESPONSE_BYTES = 4 * 1024 * 1024
_MAX_STREAM_CHARS = 1_000_000


class OpenAICompatEngine:
    """Async engine speaking the OpenAI ``/chat/completions`` dialect."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        api_key: SecretStr | None = None,
        extra_headers: dict[str, str] | None = None,
        retry_policy: RetryPolicy | None = None,
        breaker: CircuitBreaker | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be finite and > 0")
        self._timeout_s = timeout_s
        self._api_key = api_key
        self._extra_headers = dict(extra_headers or {})
        self._retry_policy = retry_policy or RetryPolicy()
        self._breaker = breaker or CircuitBreaker()
        self._sleep = sleep  # injectable for tests; None → asyncio.sleep
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout_s,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
            transport=transport,
        )

    @property
    def breaker(self) -> CircuitBreaker:
        return self._breaker

    @property
    def provider_name(self) -> str:
        return "openai-compatible"

    @property
    def model_name(self) -> str:
        return self._model

    async def aclose(self) -> None:
        await self._client.aclose()

    # ------------------------------------------------------------------ chat

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        params: ChatParams,
        on_token: TokenCallback | None = None,
    ) -> ChatResult:
        validate_messages(messages)
        # Gating, retries, and breaker accounting are owned by the resilience
        # executor (single choke point) — no outer acquire here, which would
        # deadlock HALF_OPEN recovery by consuming the single probe slot.
        return await execute_with_retries(
            lambda: self._chat_once(messages, params=params, on_token=on_token),
            policy=self._retry_policy,
            breaker=self._breaker,
            sleep=self._sleep if self._sleep is not None else asyncio.sleep,
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **self._extra_headers}
        if self._api_key is not None:
            # Attached per-request; never logged or stored elsewhere.
            headers["Authorization"] = f"Bearer {self._api_key.get_secret_value()}"
        return headers

    def _payload(
        self, messages: list[ChatMessage], params: ChatParams, *, stream: bool
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": params.max_tokens,
            "temperature": params.temperature,
        }
        if params.stop:
            payload["stop"] = list(params.stop)
        if stream:
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
        return payload

    async def _chat_once(
        self,
        messages: list[ChatMessage],
        *,
        params: ChatParams,
        on_token: TokenCallback | None,
    ) -> ChatResult:
        stream = params.stream or on_token is not None
        request = self._client.build_request(
            "POST",
            "/chat/completions",
            json=self._payload(messages, params, stream=stream),
            headers=self._headers(),
            timeout=min(params.timeout_s, self._timeout_s),
        )
        started = time.perf_counter()
        try:
            if stream:
                return await self._stream_chat(request, on_token=on_token, started=started)
            response = await self._client.send(request)
        except httpx.TimeoutException as exc:
            raise TransientProviderError("timeout") from exc
        except httpx.TransportError as exc:
            raise TransientProviderError(f"transport:{type(exc).__name__}") from exc

        try:
            self._raise_for_status(response)
            return self._parse_completion(response, started)
        finally:
            await response.aclose()

    # -------------------------------------------------------------- streaming

    async def _stream_chat(
        self,
        request: httpx.Request,
        *,
        on_token: TokenCallback | None,
        started: float,
    ) -> ChatResult:
        parts: list[str] = []
        streamed_chars = 0
        usage = Usage()
        finish_reason: str | None = None
        try:
            response = await self._client.send(request, stream=True)
        except httpx.TimeoutException as exc:
            raise TransientProviderError("timeout") from exc
        except httpx.TransportError as exc:
            raise TransientProviderError(f"transport:{type(exc).__name__}") from exc

        try:
            if response.status_code != 200:
                # Buffer the error body so _raise_for_status can classify it.
                await response.aread()
                self._raise_for_status(response)

            async for delta, chunk_usage, chunk_finish in self._iter_sse_deltas(response):
                if delta:
                    parts.append(delta)
                    streamed_chars += len(delta)
                    if streamed_chars > _MAX_STREAM_CHARS:
                        raise PermanentProviderError("response_too_large")
                    if on_token is not None:
                        await on_token(delta)
                if chunk_usage is not None:
                    usage = chunk_usage
                if chunk_finish:
                    finish_reason = chunk_finish
        except httpx.HTTPError as exc:
            # Mid-stream interruption (network drop, read timeout, malformed
            # chunk): fail fast WITHOUT retrying — tokens may already have been
            # emitted to the caller, and a silent re-stream would duplicate
            # them. The orchestrator decides how to recover (graceful event).
            raise PermanentProviderError(f"stream_interrupted:{type(exc).__name__}") from exc
        finally:
            await response.aclose()

        return ChatResult(
            content="".join(parts),
            model=self._model,
            finish_reason=finish_reason,
            usage=usage,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    async def _iter_sse_deltas(
        self, response: httpx.Response
    ) -> AsyncIterator[tuple[str, Usage | None, str | None]]:
        """Parse SSE lines into (delta_text, usage, finish_reason) tuples.

        Tolerant of provider-specific comment lines such as OpenRouter's
        ``: OPENROUTER PROCESSING`` keep-alives.
        """
        async for line in response.aiter_lines():
            if not line.startswith("data:"):
                continue  # comments, empty lines, unknown fields
            data = line[len("data:") :].strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError as exc:
                logger.warning("ai_provider_malformed_stream_chunk")
                raise PermanentProviderError("malformed_stream_chunk") from exc
            if not isinstance(chunk, dict):
                raise PermanentProviderError("invalid_stream_chunk_shape")
            choices = chunk.get("choices") or []
            delta_text = ""
            finish: str | None = None
            if choices:
                choice = choices[0]
                delta_text = str((choice.get("delta") or {}).get("content") or "")
                finish = choice.get("finish_reason")
            raw_usage = chunk.get("usage")
            chunk_usage = (
                Usage(
                    tokens_in=int(raw_usage.get("prompt_tokens") or 0),
                    tokens_out=int(raw_usage.get("completion_tokens") or 0),
                )
                if isinstance(raw_usage, dict)
                else None
            )
            yield delta_text, chunk_usage, finish

    # ---------------------------------------------------------------- parsing

    def _parse_completion(self, response: httpx.Response, started: float) -> ChatResult:
        if len(response.content) > _MAX_RESPONSE_BYTES:
            raise PermanentProviderError("response_too_large")
        latency_ms = int((time.perf_counter() - started) * 1000)
        try:
            body = response.json()
        except ValueError as exc:
            logger.warning(
                "ai_provider_malformed_response",
                content_type=response.headers.get("content-type", ""),
            )
            raise PermanentProviderError("malformed_json") from exc
        if not isinstance(body, dict):
            logger.warning("ai_provider_invalid_response_shape")
            raise PermanentProviderError("invalid_response_shape")
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            logger.warning("ai_provider_missing_choices")
            raise PermanentProviderError("missing_choices")
        message = choices[0].get("message") or {}
        if not isinstance(message, dict):
            raise PermanentProviderError("invalid_message_shape")
        raw_usage = body.get("usage") or {}
        usage = Usage(
            tokens_in=int(raw_usage.get("prompt_tokens") or 0),
            tokens_out=int(raw_usage.get("completion_tokens") or 0),
        )
        return ChatResult(
            content=str(message.get("content") or ""),
            model=str(body.get("model") or self._model),
            finish_reason=choices[0].get("finish_reason"),
            usage=usage,
            latency_ms=latency_ms,
        )

    # ----------------------------------------------------------- classification

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status == 200:
            return
        if status in RETRYABLE_STATUS_CODES:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            reason = "rate_limited" if status == 429 else f"http_{status}"
            # Structured diagnostic without secrets or body contents.
            logger.warning(
                "ai_provider_transient_failure",
                status_code=status,
                reason=reason,
                retry_after_s=retry_after,
            )
            raise TransientProviderError(reason, retry_after_s=retry_after)
        # Deterministic client errors (401/403/404/400/…): retrying cannot help.
        logger.error("ai_provider_permanent_failure", status_code=status)
        raise PermanentProviderError(f"http_{status}")

    # ------------------------------------------------------------------ health

    async def health(self) -> EngineHealth:
        started = time.perf_counter()
        try:
            response = await self._client.get(
                "/models",
                headers=self._headers(),
                timeout=min(_HEALTH_TIMEOUT_S, self._timeout_s),
            )
        except httpx.HTTPError as exc:
            return EngineHealth(
                healthy=False,
                detail=f"unreachable:{type(exc).__name__}",
                state="offline",
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
        try:
            if response.status_code == 200:
                return EngineHealth(
                    healthy=True,
                    state="online",
                    provider=self.provider_name,
                    model=self.model_name,
                    latency_ms=int((time.perf_counter() - started) * 1000),
                )
            return EngineHealth(
                healthy=False,
                detail=f"http_{response.status_code}",
                state="degraded",
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
        finally:
            await response.aclose()


def _parse_retry_after(value: str | None) -> float | None:
    """Seconds-form Retry-After only; date-form is intentionally ignored."""
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None
