"""Value types shared by every inference engine implementation.

Mirrors docs/AI-AND-RAG.md §2. Application code (tutor module, gpu-worker)
depends only on these types plus the ``InferenceEngine`` protocol — never on a
concrete provider.
"""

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


@dataclass(frozen=True, slots=True)
class ChatParams:
    """Per-request generation parameters and timeout budget."""

    max_tokens: int = 700
    temperature: float = 0.4
    stop: tuple[str, ...] = ()
    timeout_s: float = 60.0
    stream: bool = False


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
