"""OpenAICompatEngine behavior against scripted transports.

Covers the OpenRouter failure classes required by the platform spec:
429 rate limiting (with Retry-After), timeouts, 5xx, connection failure,
permanent auth errors, malformed responses, stream interruption — plus
secret hygiene: the API key never appears in logs or exception text.
"""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import SecretStr
from structlog.testing import capture_logs

from vepna.ai.errors import AiRateLimitedError, AiUnavailableError
from vepna.ai.openai_compat import OpenAICompatEngine
from vepna.ai.resilience import RetryPolicy
from vepna.ai.types import ChatMessage, ChatParams

BASE_URL = "https://openrouter.ai/api/v1"
MODEL = "stealth/ox-alpha"
KEY = SecretStr("sk-or-unit-test-key")

MESSAGES = [
    ChatMessage(role="system", content="Jsi tutor."),
    ChatMessage(role="user", content="Pomoc"),
]
OK_BODY = {
    "id": "chatcmpl-1",
    "model": MODEL,
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "Zkus podmínku if."},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 11, "completion_tokens": 7},
}


class Recorder:
    """Captures requests and replays queued responses."""

    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = responses
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0)


async def _noop_sleep(seconds: float) -> None:
    return None


def make_engine(
    recorder: Recorder,
    *,
    retry_policy: RetryPolicy | None = None,
    sleep=None,
) -> OpenAICompatEngine:
    return OpenAICompatEngine(
        base_url=BASE_URL,
        model=MODEL,
        api_key=KEY,
        transport=httpx.MockTransport(recorder.handler),
        extra_headers={"HTTP-Referer": "https://vepna.test", "X-Title": "Vepna"},
        retry_policy=retry_policy or RetryPolicy(max_attempts=3),
        sleep=sleep or _noop_sleep,
    )


# --------------------------------------------------------------- happy paths


async def test_request_shape_and_auth_header() -> None:
    rec = Recorder([httpx.Response(200, json=OK_BODY)])
    engine = make_engine(rec)

    result = await engine.chat(MESSAGES, params=ChatParams())

    assert result.content == "Zkus podmínku if."
    assert result.model == MODEL
    assert result.usage.tokens_in == 11
    assert result.usage.tokens_out == 7
    request = rec.requests[0]
    assert request.headers["authorization"] == f"Bearer {KEY.get_secret_value()}"
    assert request.headers["x-title"] == "Vepna"
    body = json.loads(request.content)
    assert body["model"] == MODEL  # from constructor/config — never hard-coded in app code
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert "stream" not in body


async def test_health_ok_and_unhealthy() -> None:
    ok_engine = make_engine(Recorder([httpx.Response(200, json={"data": []})]))
    health = await ok_engine.health()
    assert health.healthy

    down_engine = make_engine(Recorder([httpx.Response(500)]))
    bad = await down_engine.health()
    assert not bad.healthy
    assert bad.detail == "http_500"


# ---------------------------------------------------------------- rate limits


async def test_429_with_retry_after_then_recovery() -> None:
    rec = Recorder(
        [
            httpx.Response(429, headers={"Retry-After": "2"}, json={"error": "rate limited"}),
            httpx.Response(200, json=OK_BODY),
        ]
    )
    sleeper_calls: list[float] = []

    async def sleeper(seconds: float) -> None:
        sleeper_calls.append(seconds)

    engine = make_engine(rec, sleep=sleeper)
    result = await engine.chat(MESSAGES, params=ChatParams())

    assert result.content == "Zkus podmínku if."
    assert len(rec.requests) == 2
    assert len(sleeper_calls) == 1
    assert sleeper_calls[0] >= 2.0  # server-provided Retry-After honored


async def test_persistent_429_maps_to_rate_limited_error() -> None:
    rec = Recorder([httpx.Response(429, headers={"Retry-After": "0"}, json={}) for _ in range(3)])
    engine = make_engine(rec, retry_policy=RetryPolicy(max_attempts=3))

    with pytest.raises(AiRateLimitedError):
        await engine.chat(MESSAGES, params=ChatParams())
    assert len(rec.requests) == 3  # bounded retries — never infinite


# ---------------------------------------------------------- permanent failures


async def test_auth_error_fails_fast_without_retry() -> None:
    rec = Recorder([httpx.Response(401, json={"error": "invalid key"})])
    engine = make_engine(rec)

    with pytest.raises(AiUnavailableError):
        await engine.chat(MESSAGES, params=ChatParams())
    assert len(rec.requests) == 1  # no retry on deterministic auth failure


async def test_malformed_json_is_permanent_failure() -> None:
    rec = Recorder([httpx.Response(200, content=b"<html>gateway junk</html>")])
    engine = make_engine(rec)

    with pytest.raises(AiUnavailableError):
        await engine.chat(MESSAGES, params=ChatParams())
    assert len(rec.requests) == 1


async def test_missing_choices_is_failure() -> None:
    rec = Recorder([httpx.Response(200, json={"object": "chat.completion"})])
    engine = make_engine(rec)

    with pytest.raises(AiUnavailableError):
        await engine.chat(MESSAGES, params=ChatParams())


async def test_timeout_retries_bounded() -> None:
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        raise httpx.ConnectTimeout("upstream hung", request=request)

    engine = OpenAICompatEngine(
        base_url=BASE_URL,
        model=MODEL,
        api_key=KEY,
        transport=httpx.MockTransport(handler),
        retry_policy=RetryPolicy(max_attempts=3),
        sleep=_noop_sleep,
    )
    with pytest.raises(AiUnavailableError):
        await engine.chat(MESSAGES, params=ChatParams())
    assert attempts["n"] == 3


async def test_server_error_retries_then_succeeds() -> None:
    rec = Recorder([httpx.Response(502), httpx.Response(200, json=OK_BODY)])
    engine = make_engine(rec)

    result = await engine.chat(MESSAGES, params=ChatParams())
    assert result.usage.tokens_out == 7
    assert len(rec.requests) == 2


# ------------------------------------------------------------------ streaming


def _sse(chunks: list[str], *, include_usage_chunk: bool = True) -> AsyncIterator[bytes]:
    """Build an SSE body incl. OpenRouter-style keep-alive comment lines.

    Returns an ASYNC iterator: httpx's AsyncClient requires an async byte
    stream when sending with ``stream=True`` and asserts otherwise.
    """
    lines: list[bytes] = [b": OPENROUTER PROCESSING\n\n"]
    for i, chunk_text in enumerate(chunks):
        payload: dict = {"choices": [{"delta": {"content": chunk_text}, "finish_reason": None}]}
        if include_usage_chunk and i == len(chunks) - 1:
            payload["usage"] = {"prompt_tokens": 9, "completion_tokens": 4}
        lines.append(f"data: {json.dumps(payload)}\n\n".encode())
    lines.append(b"data: [DONE]\n\n")

    async def stream() -> AsyncIterator[bytes]:
        for line in lines:
            yield line

    return stream()


async def test_streaming_parses_chunks_comments_and_usage() -> None:
    rec = Recorder([httpx.Response(200, content=_sse(["Ahoj, ", "jak ", "jsme?"]))])
    engine = make_engine(rec)
    tokens: list[str] = []

    async def on_token(token: str) -> None:
        tokens.append(token)

    result = await engine.chat(MESSAGES, params=ChatParams(), on_token=on_token)

    assert "".join(tokens) == "Ahoj, jak jsme?"
    assert result.content == "Ahoj, jak jsme?"
    body = json.loads(rec.requests[0].content)
    assert body["stream"] is True
    assert body["stream_options"] == {"include_usage": True}


async def test_mid_stream_interruption_fails_fast_without_retry() -> None:
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1

        async def gen() -> AsyncIterator[bytes]:
            yield b'data: {"choices":[{"delta":{"content":"part"}}]}\n\n'
            raise httpx.ReadError("connection dropped mid-stream", request=request)

        return httpx.Response(200, content=gen())

    engine = OpenAICompatEngine(
        base_url=BASE_URL,
        model=MODEL,
        api_key=KEY,
        transport=httpx.MockTransport(handler),
        retry_policy=RetryPolicy(max_attempts=3),
        sleep=_noop_sleep,
    )
    seen: list[str] = []

    async def on_token(token: str) -> None:
        seen.append(token)

    with pytest.raises(AiUnavailableError):
        await engine.chat(MESSAGES, params=ChatParams(), on_token=on_token)

    assert attempts["n"] == 1  # never silently re-streams duplicated tokens
    assert seen == ["part"]  # partial output surfaced once, no duplication


# ------------------------------------------------------------ secret hygiene


async def test_api_key_never_appears_in_logs_or_errors() -> None:
    secret = KEY.get_secret_value()
    rec = Recorder(
        [
            httpx.Response(500),
            httpx.Response(401, json={"error": "bad key"}),
        ]
    )
    engine = make_engine(rec, retry_policy=RetryPolicy(max_attempts=2))

    with capture_logs() as logs, pytest.raises(AiUnavailableError) as excinfo:
        await engine.chat(MESSAGES, params=ChatParams())

    assert secret not in str(excinfo.value)
    for event in logs:
        serialized = json.dumps(event, default=str)
        assert secret not in serialized
