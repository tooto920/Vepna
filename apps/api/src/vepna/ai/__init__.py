"""Vepna AI subsystem — provider-agnostic inference (docs/AI-AND-RAG.md §2)."""

from vepna.ai.base import InferenceEngine
from vepna.ai.errors import AiRateLimitedError, AiUnavailableError
from vepna.ai.factory import (
    build_engine_from_settings,
    get_inference_engine,
    shutdown_inference_engine,
)
from vepna.ai.types import (
    ChatMessage,
    ChatParams,
    ChatResult,
    EngineHealth,
    Usage,
)

__all__ = [
    "AiRateLimitedError",
    "AiUnavailableError",
    "ChatMessage",
    "ChatParams",
    "ChatResult",
    "EngineHealth",
    "InferenceEngine",
    "Usage",
    "build_engine_from_settings",
    "get_inference_engine",
    "shutdown_inference_engine",
]
