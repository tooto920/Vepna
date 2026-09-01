import pytest

from vepna.ai.fake import FakeEngine
from vepna.ai.types import ChatMessage, ChatParams


def test_individual_ai_messages_are_bounded() -> None:
    with pytest.raises(ValueError, match="16000"):
        ChatMessage(role="user", content="x" * 16_001)


def test_ai_stop_sequences_are_bounded() -> None:
    with pytest.raises(ValueError, match="at most 8"):
        ChatParams(stop=tuple(str(index) for index in range(9)))
    with pytest.raises(ValueError, match="at most 8"):
        ChatParams(stop=("x" * 101,))


@pytest.mark.asyncio
async def test_total_ai_prompt_size_is_bounded_at_provider_boundary() -> None:
    engine = FakeEngine()
    messages = [ChatMessage(role="user", content="x" * 16_000) for _ in range(5)]
    with pytest.raises(ValueError, match="total character"):
        await engine.chat(messages, params=ChatParams())
