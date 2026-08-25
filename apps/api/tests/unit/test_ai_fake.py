"""FakeEngine contract: deterministic results, streaming parity, no network."""

import pytest

from vepna.ai.fake import FakeEngine
from vepna.ai.types import ChatMessage, ChatParams


async def test_fake_engine_returns_deterministic_result() -> None:
    engine = FakeEngine(reply="Zkusme cyklus for.")
    result = await engine.chat(
        [ChatMessage(role="user", content="Jak na smyčku?")],
        params=ChatParams(),
    )
    assert result.content.startswith("[FAKE]")
    assert result.usage.tokens_out > 0
    assert len(engine.calls) == 1


async def test_fake_engine_streams_in_chunks_and_concatenates() -> None:
    engine = FakeEngine(reply="abcdefghij")
    tokens: list[str] = []

    async def collect(token: str) -> None:
        tokens.append(token)

    result = await engine.chat(
        [ChatMessage(role="assistant", content="x")],
        params=ChatParams(),
        on_token=collect,
    )
    assert "".join(tokens) == result.content
    assert len(tokens) > 1  # genuinely chunked, not one blob


@pytest.mark.parametrize("delay", [0.0])
async def test_fake_engine_health(delay: float) -> None:
    engine = FakeEngine()
    health = await engine.health()
    assert health.healthy
    assert "key" not in health.detail
