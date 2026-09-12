"""Native Ollama inference engine.

The browser never calls this transport.  Vepna's authenticated tutor service
assembles authorized context, applies quotas and then invokes this provider
through :class:`InferenceEngine`.

Ollama's native API is used instead of its compatibility shim so health checks
can distinguish an unreachable server from a running server that does not have
the configured model installed.  Provider response bodies are never logged.
"""

from __future__ import annotations

import asyncio
import json
import math
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import httpx

from vepna.ai.errors import (
    AiModelUnavailableError,
    AiRateLimitedError,
    AiUnavailableError,
)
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

_HEALTH_TIMEOUT_S = 5.0
_MAX_HEALTH_RESPONSE_BYTES = 2 * 1024 * 1024


class ModelUnavailableProviderError(PermanentProviderError):
    """Internal signal that Ollama is online but cannot serve the model."""


def _classify_failure(exc: Exception) -> Exception:
    if isinstance(exc, ModelUnavailableProviderError):
        return AiModelUnavailableError()
    if isinstance(exc, TransientProviderError) and exc.reason == "rate_limited":
        return AiRateLimitedError()
    return AiUnavailableError()


class OllamaEngine:
    """Async engine for Ollama's ``/api/chat`` and ``/api/tags`` endpoints."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout_s: float = 60.0,
        max_response_chars: int = 12_000,
        retry_policy: RetryPolicy | None = None,
        breaker: CircuitBreaker | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be finite and > 0")
        if not 512 <= max_response_chars <= 64_000:
            raise ValueError("max_response_chars must be between 512 and 64000")
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout_s = timeout_s
        self._max_response_chars = max_response_chars
        self._retry_policy = retry_policy or RetryPolicy()
        self._breaker = breaker or CircuitBreaker()
        self._sleep = sleep or asyncio.sleep
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout_s,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=10),
            transport=transport,
        )

    @property
    def provider_name(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def breaker(self) -> CircuitBreaker:
        return self._breaker

    async def aclose(self) -> None:
        await self._client.aclose()

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        params: ChatParams,
        on_token: TokenCallback | None = None,
    ) -> ChatResult:
        validate_messages(messages)
        return await execute_with_retries(
            lambda: self._chat_once(messages, params=params, on_token=on_token),
            policy=self._retry_policy,
            breaker=self._breaker,
            classify_failure=_classify_failure,
            sleep=self._sleep,
        )

    def _payload(
        self,
        messages: list[ChatMessage],
        params: ChatParams,
        *,
        stream: bool,
    ) -> dict[str, Any]:
        options: dict[str, Any] = {
            "temperature": params.temperature,
            "num_predict": params.max_tokens,
        }
        if params.stop:
            options["stop"] = list(params.stop)
        return {
            "model": self._model,
            "messages": [{"role": item.role, "content": item.content} for item in messages],
            "stream": stream,
            "think": False,
            "options": options,
        }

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
            "/api/chat",
            json=self._payload(messages, params, stream=stream),
            timeout=min(params.timeout_s, self._timeout_s),
        )
        started = time.perf_counter()
        try:
            response = await self._client.send(request, stream=stream)
        except httpx.TimeoutException as exc:
            raise TransientProviderError("timeout") from exc
        except httpx.TransportError as exc:
            raise TransientProviderError(f"transport:{type(exc).__name__}") from exc

        try:
            if response.status_code != 200:
                await response.aread()
                self._raise_for_status(response)
            if stream:
                return await self._parse_stream(response, on_token=on_token, started=started)
            await response.aread()
            return self._parse_completion(response, started)
        finally:
            await response.aclose()

    async def _parse_stream(
        self,
        response: httpx.Response,
        *,
        on_token: TokenCallback | None,
        started: float,
    ) -> ChatResult:
        parts: list[str] = []
        char_count = 0
        usage = Usage()
        finish_reason: str | None = None
        model = self._model
        try:
            async for payload in self._iter_ndjson(response):
                message = payload.get("message")
                if not isinstance(message, dict):
                    raise PermanentProviderError("invalid_message_shape")
                delta = message.get("content", "")
                if not isinstance(delta, str):
                    raise PermanentProviderError("invalid_message_content")
                if delta:
                    char_count += len(delta)
                    if char_count > self._max_response_chars:
                        raise PermanentProviderError("response_too_large")
                    parts.append(delta)
                    if on_token is not None:
                        await on_token(delta)
                if isinstance(payload.get("model"), str):
                    model = payload["model"]
                if payload.get("done") is True:
                    finish_reason = str(payload.get("done_reason") or "stop")
                    usage = Usage(
                        tokens_in=_safe_nonnegative_int(payload.get("prompt_eval_count")),
                        tokens_out=_safe_nonnegative_int(payload.get("eval_count")),
                    )
        except httpx.HTTPError as exc:
            # Tokens may already be visible; retrying would duplicate output.
            raise PermanentProviderError(f"stream_interrupted:{type(exc).__name__}") from exc

        return ChatResult(
            content="".join(parts),
            model=model,
            finish_reason=finish_reason,
            usage=usage,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    async def _iter_ndjson(self, response: httpx.Response) -> AsyncIterator[dict[str, Any]]:
        async for line in response.aiter_lines():
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                logger.warning("ollama_malformed_stream_chunk")
                raise PermanentProviderError("malformed_stream_chunk") from exc
            if not isinstance(payload, dict):
                raise PermanentProviderError("invalid_stream_chunk_shape")
            yield payload

    def _parse_completion(self, response: httpx.Response, started: float) -> ChatResult:
        if len(response.content) > self._max_response_chars * 4:
            raise PermanentProviderError("response_too_large")
        try:
            payload = response.json()
        except ValueError as exc:
            logger.warning("ollama_malformed_response")
            raise PermanentProviderError("malformed_json") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("message"), dict):
            raise PermanentProviderError("invalid_response_shape")
        content = payload["message"].get("content")
        if not isinstance(content, str) or len(content) > self._max_response_chars:
            raise PermanentProviderError("invalid_or_oversized_content")
        return ChatResult(
            content=content,
            model=str(payload.get("model") or self._model),
            finish_reason=str(payload.get("done_reason") or "stop"),
            usage=Usage(
                tokens_in=_safe_nonnegative_int(payload.get("prompt_eval_count")),
                tokens_out=_safe_nonnegative_int(payload.get("eval_count")),
            ),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.status_code == 404:
            logger.warning("ollama_model_unavailable", model=self._model)
            raise ModelUnavailableProviderError("model_unavailable")
        if response.status_code in RETRYABLE_STATUS_CODES:
            reason = (
                "rate_limited" if response.status_code == 429 else f"http_{response.status_code}"
            )
            logger.warning(
                "ollama_transient_failure",
                status_code=response.status_code,
                reason=reason,
            )
            raise TransientProviderError(reason)
        logger.error("ollama_permanent_failure", status_code=response.status_code)
        raise PermanentProviderError(f"http_{response.status_code}")

    async def list_models(self) -> tuple[str, ...]:
        """Return installed model names without exposing host diagnostics."""
        response = await self._client.get(
            "/api/tags",
            timeout=min(_HEALTH_TIMEOUT_S, self._timeout_s),
        )
        try:
            if response.status_code != 200:
                self._raise_for_status(response)
            if len(response.content) > _MAX_HEALTH_RESPONSE_BYTES:
                raise PermanentProviderError("health_response_too_large")
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
                raise PermanentProviderError("invalid_models_response")
            names: set[str] = set()
            for item in payload["models"]:
                if not isinstance(item, dict):
                    continue
                for key in ("name", "model"):
                    name = item.get(key)
                    if isinstance(name, str) and 0 < len(name) <= 200:
                        names.add(name)
            return tuple(sorted(names))
        finally:
            await response.aclose()

    async def health(self) -> EngineHealth:
        started = time.perf_counter()
        try:
            models = await self.list_models()
        except (httpx.HTTPError, PermanentProviderError) as exc:
            logger.warning("ollama_health_failed", error_type=type(exc).__name__)
            return EngineHealth(
                healthy=False,
                detail=f"unreachable:{type(exc).__name__}",
                state="offline",
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )
        available = _model_is_available(self._model, models)
        return EngineHealth(
            healthy=available,
            detail="" if available else "model_unavailable",
            state="online" if available else "model_unavailable",
            provider=self.provider_name,
            model=self.model_name,
            model_available=available,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


def _model_is_available(configured: str, models: tuple[str, ...]) -> bool:
    return configured in models or (":" not in configured and f"{configured}:latest" in models)


def _safe_nonnegative_int(value: object) -> int:
    if not isinstance(value, str | bytes | bytearray | int | float):
        return 0
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, number)
