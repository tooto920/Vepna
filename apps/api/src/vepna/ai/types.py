"""Value types shared by every inference engine implementation.

Mirrors docs/AI-AND-RAG.md §2. Application code (tutor module, gpu-worker)
depends only on these types plus the ``InferenceEngine`` protocol — never on a
concrete provider.
"""

import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal

Role = Literal["system", "user", "assistant"]
HealthState = Literal["online", "model_unavailable", "offline", "degraded"]
MAX_CHAT_MESSAGES = 50
MAX_MESSAGE_CHARS = 16_000
MAX_TOTAL_MESSAGE_CHARS = 64_000

TokenCallback = Callable[[str], Awaitable[None]]
"""Async callback invoked with each incremental text chunk during streaming."""


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """A single conversation message. ``content`` is plain text."""

    role: Role
    content: str

    def __post_init__(self) -> None:
        if len(self.content) > MAX_MESSAGE_CHARS:
            raise ValueError(f"message content exceeds the {MAX_MESSAGE_CHARS} character limit")


@dataclass(frozen=True, slots=True)
class ChatParams:
    """Per-request generation parameters and timeout budget."""

    max_tokens: int = 700
    temperature: float = 0.4
    stop: tuple[str, ...] = ()
    timeout_s: float = 60.0
    stream: bool = False

    def __post_init__(self) -> None:
        if not 1 <= self.max_tokens <= 8192:
            raise ValueError("max_tokens must be between 1 and 8192")
        if not math.isfinite(self.temperature) or not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be finite and between 0 and 2")
        if not math.isfinite(self.timeout_s) or not 0 < self.timeout_s <= 300:
            raise ValueError("timeout_s must be finite and between 0 and 300 seconds")
        if len(self.stop) > 8 or any(not value or len(value) > 100 for value in self.stop):
            raise ValueError("stop must contain at most 8 non-empty strings of 100 characters")


@dataclass(frozen=True, slots=True)
class Usage:
    """Token metering reported by the provider (zeros when unavailable)."""

    tokens_in: int = 0
    tokens_out: int = 0


@dataclass(frozen=True, slots=True)
class ChatResult:
    """Final result of one chat completion (streamed or not)."""

    content: str
    model: str
    finish_reason: str | None = None
    usage: Usage = field(default_factory=Usage)
    latency_ms: int = 0


@dataclass(frozen=True, slots=True)
class EngineHealth:
    """Provider health probe result. ``detail`` must never contain secrets."""

    healthy: bool
    detail: str = ""
    state: HealthState = "offline"
    provider: str = ""
    model: str = ""
    model_available: bool | None = None
    latency_ms: int = 0


def validate_messages(messages: list[ChatMessage]) -> None:
    """Enforce provider-independent prompt bounds at the abstraction boundary."""
    if not messages:
        raise ValueError("at least one chat message is required")
    if len(messages) > MAX_CHAT_MESSAGES:
        raise ValueError("too many chat messages")
    if sum(len(message.content) for message in messages) > MAX_TOTAL_MESSAGE_CHARS:
        raise ValueError("chat message content exceeds the total character limit")
