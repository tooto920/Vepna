"""Native Ollama protocol, health classification and failure behavior."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest

from vepna.ai.errors import AiModelUnavailableError
from vepna.ai.ollama import OllamaEngine
from vepna.ai.resilience import RetryPolicy
from vepna.ai.types import ChatMessage, ChatParams

MESSAGES = [ChatMessage(role="user", content="Proč funkce vrací None?")]


def _engine(handler) -> OllamaEngine:
    return OllamaEngine(
        base_url="http://ollama:11434",
        model="qwen2.5-coder:7b",
        transport=httpx.MockTransport(handler),
        retry_policy=RetryPolicy(max_attempts=1),
    )


async def test_health_distinguishes_ready_and_missing_model() -> None:
    ready = _engine(
        lambda _request: httpx.Response(
            200,
            json={"models": [{"name": "qwen2.5-coder:7b", "model": "qwen2.5-coder:7b"}]},
        )
    )
    health = await ready.health()
    assert health.healthy
    assert health.state == "online"
    assert health.model_available is True

    missing = _engine(lambda _request: httpx.Response(200, json={"models": []}))
    health = await missing.health()
    assert not health.healthy
    assert health.state == "model_unavailable"
    assert health.model_available is False


async def test_non_streaming_chat_uses_native_ollama_contract() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5-coder:7b",
                "message": {"role": "assistant", "content": "Zkus klíčové slovo return."},
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 12,
                "eval_count": 7,
            },
        )

    result = await _engine(handler).chat(MESSAGES, params=ChatParams())

    assert result.content == "Zkus klíčové slovo return."
    assert result.usage.tokens_in == 12
    assert requests[0].url.path == "/api/chat"
    payload = json.loads(requests[0].content)
    assert payload["model"] == "qwen2.5-coder:7b"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["options"]["num_predict"] == 700


async def test_streaming_chat_parses_ndjson_and_usage() -> None:
    async def body() -> AsyncIterator[bytes]:
        yield b'{"model":"qwen2.5-coder:7b","message":{"content":"Zkus "},"done":false}\n'
        yield (
            b'{"model":"qwen2.5-coder:7b","message":{"content":"return."},'
            b'"done":true,"done_reason":"stop","prompt_eval_count":10,"eval_count":3}\n'
        )

    engine = _engine(lambda _request: httpx.Response(200, content=body()))
    tokens: list[str] = []

    async def on_token(token: str) -> None:
        tokens.append(token)

    result = await engine.chat(MESSAGES, params=ChatParams(stream=True), on_token=on_token)

    assert tokens == ["Zkus ", "return."]
    assert result.content == "Zkus return."
    assert result.usage.tokens_out == 3


async def test_model_not_found_has_a_safe_specific_error() -> None:
    engine = _engine(lambda _request: httpx.Response(404, json={"error": "model missing"}))
    with pytest.raises(AiModelUnavailableError) as excinfo:
        await engine.chat(MESSAGES, params=ChatParams())
    assert "model missing" not in str(excinfo.value)


async def test_health_connection_failure_is_offline() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("private host details", request=request)

    health = await _engine(handler).health()
    assert not health.healthy
    assert health.state == "offline"
    assert "private host details" not in health.detail
