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

TokenCallback = Callable[[str], Awaitable[None]]
"""Async callback invoked with each incremental text chunk during streaming."""


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """A single conversation message. ``content`` is plain text."""

    role: Role
    content: str

    def __post_init__(self) -> None:
        if len(self.content) > 100_000:
            raise ValueError("message content exceeds the 100000 character limit")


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
