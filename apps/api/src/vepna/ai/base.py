"""The narrow interface every inference backend must satisfy.

Application code depends on this protocol only (AI-AND-RAG §2). Implementations
live beside it: ``openai_compat.OpenAICompatEngine`` (covers OpenRouter,
Ollama /v1, vLLM, LiteLLM — any OpenAI-shaped API) and ``fake.FakeEngine``
(tests/CI). The model is never the authorization boundary; callers assemble
all context server-side before invoking ``chat``.
"""

from typing import Protocol

from vepna.ai.types import ChatMessage, ChatParams, ChatResult, EngineHealth, TokenCallback


class InferenceEngine(Protocol):
    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    async def chat(
        self,
        messages: list[ChatMessage],
        *,
        params: ChatParams,
        on_token: TokenCallback | None = None,
    ) -> ChatResult:
        """Run one chat completion. Streams via ``on_token`` when supported."""
        ...

    async def health(self) -> EngineHealth:
        """Cheap liveness probe of the configured provider."""
        ...
