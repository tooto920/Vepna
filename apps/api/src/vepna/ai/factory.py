"""Provider selection from configuration.

The application never hard-codes a provider or model name; both come from
settings (environment). Development default is ``fake`` so the platform boots
and tests run with no API key present. Switching to OpenRouter is:

    VEPNA_AI_PROVIDER=openrouter
    VEPNA_AI_MODEL=stealth/ox-alpha
    VEPNA_OPENROUTER_API_KEY=<secret from env/secret manager>

The same engine class later serves Ollama/vLLM by changing provider + base URL.
"""

from functools import lru_cache

from vepna.ai.base import InferenceEngine
from vepna.ai.fake import FakeEngine
from vepna.ai.ollama import OllamaEngine
from vepna.ai.openai_compat import OpenAICompatEngine
from vepna.ai.resilience import CircuitBreaker, RetryPolicy
from vepna.ai.types import ChatMessage, ChatParams, ChatResult  # noqa: F401
from vepna.config import get_settings
from vepna.logging import get_logger

logger = get_logger(__name__)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OLLAMA_BASE_URL = "http://127.0.0.1:11434"

# Recommended (not secret) attribution headers OpenRouter asks apps to send.
_OPENROUTER_EXTRA_HEADERS = {"HTTP-Referer": "https://vepna.local", "X-Title": "Vepna"}

ALLOWED_PROVIDERS = frozenset({"fake", "openrouter", "ollama"})


def build_engine_from_settings() -> InferenceEngine:
    """Construct the configured engine. Raises ValueError on misconfiguration."""
    settings = get_settings()
    if settings.ai_provider not in ALLOWED_PROVIDERS:
        raise ValueError(
            f"VEPNA_AI_PROVIDER must be one of {sorted(ALLOWED_PROVIDERS)}, "
            f"got {settings.ai_provider!r}"
        )

    retry_policy = RetryPolicy(
        max_attempts=settings.ai_max_attempts,
        base_delay_s=settings.ai_backoff_base_s,
        max_delay_s=settings.ai_backoff_max_s,
    )
    breaker = CircuitBreaker(
        failure_threshold=settings.ai_breaker_failure_threshold,
        open_seconds=settings.ai_breaker_open_s,
    )

    if settings.ai_provider == "fake":
        return FakeEngine()

    if settings.ai_provider == "openrouter":
        if settings.openrouter_api_key is None:
            raise ValueError(
                "VEPNA_OPENROUTER_API_KEY is required when VEPNA_AI_PROVIDER=openrouter"
            )
        logger.info("ai_engine_selected", provider="openrouter", model=settings.ai_model)
        return OpenAICompatEngine(
            base_url=settings.ai_base_url or OPENROUTER_BASE_URL,
            model=settings.ai_model,
            timeout_s=settings.ai_request_timeout_s,
            api_key=settings.openrouter_api_key,
            extra_headers=_OPENROUTER_EXTRA_HEADERS,
            retry_policy=retry_policy,
            breaker=breaker,
        )

    # Ollama (pilot / self-hosted). The native API provides model-aware health
    # and NDJSON streaming while preserving the provider-neutral contract.
    logger.info("ai_engine_selected", provider="ollama", model=settings.ai_model)
    return OllamaEngine(
        base_url=settings.ai_base_url or OLLAMA_BASE_URL,
        model=settings.ai_model,
        timeout_s=settings.ai_request_timeout_s,
        max_response_chars=settings.ai_max_response_chars,
        retry_policy=retry_policy,
        breaker=breaker,
    )


@lru_cache(maxsize=1)
def get_inference_engine() -> InferenceEngine:
    """Process-wide engine (mirrors ``db.get_engine`` conventions)."""
    return build_engine_from_settings()


async def shutdown_inference_engine() -> None:
    """Release provider connections on process shutdown."""
    if get_inference_engine.cache_info().currsize == 0:
        return
    engine = get_inference_engine()
    aclose = getattr(engine, "aclose", None)
    if aclose is not None:
        await aclose()
    get_inference_engine.cache_clear()
