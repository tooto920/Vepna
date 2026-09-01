"""Deterministic engine for tests and CI — E2E runs without a GPU or key.

Contract parity with real engines (OPERATIONS §3.1): same envelope semantics
(ChatResult/Usage/streaming callbacks), zero network. Responses are prefixed
with ``[FAKE]`` so stray usage is obvious in test output.
"""

import asyncio

from vepna.ai.types import (
    ChatMessage,
    ChatParams,
    ChatResult,
    EngineHealth,
    TokenCallback,
    Usage,
    validate_messages,
)


class FakeEngine:
    """Scripted responses; optional latency and failure injection for tests."""

    def __init__(
        self,
        *,
        reply: str = "Ahoj! Jsem Vepna tutor (fake). Co zkoušíš vyřešit?",
        model: str = "fake-model",
        delay_s: float = 0.0,
        error: Exception | None = None,
    ) -> None:
        self._reply = reply
        self._model = model
        self._delay_s = delay_s
        self._error = error
        self.calls: list[list[ChatMessage]] = []

    @property
    def provider_name(self) -> str:
        return "fake"

    @property
    def model_name(self) -> str:
        return self._model

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        params: ChatParams,
        on_token: TokenCallback | None = None,
    ) -> ChatResult:
        validate_messages(messages)
        self.calls.append(list(messages))
        if self._delay_s:
            await asyncio.sleep(self._delay_s)
        if self._error is not None:
            raise self._error
        text = f"[FAKE] {self._reply}"
        if on_token is not None:
            # Emit in fixed-size chunks to exercise streaming consumers.
            for i in range(0, len(text), 8):
                await on_token(text[i : i + 8])
        return ChatResult(
            content=text,
            model=self._model,
            finish_reason="stop",
            usage=Usage(
                tokens_in=sum(len(m.content) for m in messages) // 4, tokens_out=len(text) // 4
            ),
            latency_ms=1,
        )

    async def health(self) -> EngineHealth:
        return EngineHealth(
            healthy=True,
            detail="fake",
            state="online",
            provider=self.provider_name,
            model=self.model_name,
            model_available=True,
        )
