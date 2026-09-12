"""Resilience primitives for outbound provider calls.

- ``CircuitBreaker``: per-engine breaker (closed → open → half-open). While
  open, calls short-circuit locally without touching the network, so a dead or
  throttled provider cannot consume worker capacity or cause retry storms
  (AI-AND-RAG §4).
- ``execute_with_retries``: bounded attempts, exponential backoff with full
  jitter, honoring server-provided ``Retry-After``. Never retries forever and
  never retries deterministic client errors (4xx except 408/429).

No secrets ever pass through these helpers' logs — only status codes and error
class names.
"""

import asyncio
import math
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum, auto
from typing import TypeVar

from vepna.ai.errors import AiRateLimitedError, AiUnavailableError
from vepna.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")

# Status codes worth retrying: request timeouts, upstream capacity, transient
# gateway failures. 529 is Cloudflare "provider overloaded" (seen from shared
# OpenRouter pools) — classified as capacity limiting, not an app crash.
RETRYABLE_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504, 529})


class BreakerState(Enum):
    CLOSED = auto()
    OPEN = auto()
    HALF_OPEN = auto()


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 3  # total attempts, not retries
    base_delay_s: float = 0.5
    max_delay_s: float = 8.0

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if not math.isfinite(self.base_delay_s) or self.base_delay_s < 0:
            raise ValueError("base_delay_s must be finite and >= 0")
        if not math.isfinite(self.max_delay_s) or self.max_delay_s < self.base_delay_s:
            raise ValueError("max_delay_s must be finite and >= base_delay_s")


class TransientProviderError(Exception):
    """Internal signal: the failure is retryable. Never escapes this module."""

    def __init__(self, reason: str, retry_after_s: float | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.retry_after_s = retry_after_s


class PermanentProviderError(Exception):
    """Internal signal: deterministic failure (auth, bad request, malformed
    payload). Retrying cannot help; still counts toward the circuit breaker."""


class CircuitBreaker:
    """Single-event-loop breaker using a monotonic clock."""

    def __init__(
        self,
        *,
        failure_threshold: int = 5,
        open_seconds: float = 30.0,
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be >= 1")
        if not math.isfinite(open_seconds) or open_seconds < 0:
            raise ValueError("open_seconds must be finite and >= 0")
        self._failure_threshold = failure_threshold
        self._open_seconds = open_seconds
        self._state = BreakerState.CLOSED
        self._consecutive_failures = 0
        self._opened_at = 0.0
        self._half_open_probe_in_flight = False
        self._lock = asyncio.Lock()

    @property
    def state(self) -> BreakerState:
        if self._state is BreakerState.OPEN and (
            time.monotonic() - self._opened_at >= self._open_seconds
        ):
            return BreakerState.HALF_OPEN
        return self._state

    async def acquire(self) -> None:
        """Reserve permission for one call; raise if the breaker blocks it."""
        async with self._lock:
            state = self.state
            if state is BreakerState.OPEN:
                raise AiUnavailableError()
            if state is BreakerState.HALF_OPEN:
                if self._half_open_probe_in_flight:
                    # Only one probe at a time until the provider proves itself.
                    raise AiUnavailableError()
                self._half_open_probe_in_flight = True

    async def record_success(self) -> None:
        async with self._lock:
            self._consecutive_failures = 0
            self._state = BreakerState.CLOSED
            self._half_open_probe_in_flight = False

    async def release_probe(self) -> None:
        """Clear the half-open probe reservation.

        Called by engines in a ``finally`` block so a cancelled or
        unexpectedly-raising probe cannot wedge the breaker in HALF_OPEN with
        the single probe slot consumed forever.
        """
        async with self._lock:
            self._half_open_probe_in_flight = False

    async def record_failure(self) -> None:
        async with self._lock:
            self._half_open_probe_in_flight = False
            self._consecutive_failures += 1
            if self._consecutive_failures >= self._failure_threshold:
                if self._state is not BreakerState.OPEN:
                    logger.warning(
                        "ai_breaker_opened",
                        consecutive_failures=self._consecutive_failures,
                        open_seconds=self._open_seconds,
                    )
                self._state = BreakerState.OPEN
                self._opened_at = time.monotonic()


def _default_classify(exc: Exception) -> Exception:
    if isinstance(exc, TransientProviderError) and exc.reason == "rate_limited":
        return AiRateLimitedError()
    return AiUnavailableError()


def _backoff_delay(*, attempt: int, policy: RetryPolicy, retry_after_s: float | None) -> float:
    """Exponential backoff with full jitter; server Retry-After wins when larger."""
    exponent = max(0, attempt - 1)
    exp: float = min(policy.max_delay_s, policy.base_delay_s * (2.0**exponent))
    jittered: float = (secrets.randbelow(1_000_001) / 1_000_000.0) * exp
    if retry_after_s is not None:
        return max(jittered, min(retry_after_s, policy.max_delay_s))
    return jittered


async def execute_with_retries(
    operation: Callable[[], Awaitable[T]],
    *,
    policy: RetryPolicy,
    breaker: CircuitBreaker | None = None,
    classify_failure: Callable[[Exception], Exception] | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """Run ``operation`` under the retry policy.

    ``operation`` raises :class:`TransientProviderError` for retryable
    conditions (optionally carrying a server-provided ``retry_after_s``) or
    :class:`PermanentProviderError` for deterministic ones; any other exception
    propagates untouched. Failures are mapped to domain errors exactly once, on
    the way out. Both failure classes count toward the circuit breaker.

    When a breaker is supplied it also GATES execution: while OPEN the call
    short-circuits with :class:`AiUnavailableError` before the operation runs,
    and only one probe at a time passes while HALF_OPEN.
    """
    last_transient: TransientProviderError | None = None
    if breaker is not None:
        # Gate before any work; raises AiUnavailableError while OPEN.
        await breaker.acquire()
    try:
        for attempt in range(1, policy.max_attempts + 1):
            try:
                result = await operation()
            except TransientProviderError as exc:
                last_transient = exc
                if attempt == policy.max_attempts:
                    break
                delay = _backoff_delay(
                    attempt=attempt, policy=policy, retry_after_s=exc.retry_after_s
                )
                logger.info(
                    "ai_provider_retry",
                    attempt=attempt,
                    next_delay_s=round(delay, 3),
                    reason=exc.reason,
                )
                await sleep(delay)
                continue
            except Exception as exc:
                # Deterministic failure: no retries, but the breaker must see it.
                if breaker is not None:
                    await breaker.record_failure()
                mapped = classify_failure(exc) if classify_failure else _default_classify(exc)
                raise mapped from exc
            else:
                if breaker is not None:
                    await breaker.record_success()
                return result

        if last_transient is None:  # defensive invariant; loop exits here only after failure
            raise RuntimeError("retry executor exited without a result or failure")
        if breaker is not None:
            await breaker.record_failure()
        raise (
            classify_failure(last_transient)
            if classify_failure
            else _default_classify(last_transient)
        )
    finally:
        # Idempotent safety net: clears the half-open probe reservation even if
        # the call was cancelled mid-flight or an unexpected exception escaped.
        if breaker is not None:
            await breaker.release_probe()
