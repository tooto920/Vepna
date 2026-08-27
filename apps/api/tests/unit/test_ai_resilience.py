"""Resilience semantics: retries, backoff/jitter/Retry-After, circuit breaker."""

import asyncio

import pytest

from vepna.ai.errors import AiRateLimitedError, AiUnavailableError
from vepna.ai.resilience import (
    BreakerState,
    CircuitBreaker,
    PermanentProviderError,
    RetryPolicy,
    TransientProviderError,
    execute_with_retries,
)


class FakeSleeper:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


async def test_success_on_first_attempt() -> None:
    calls = {"n": 0}

    async def op() -> str:
        calls["n"] += 1
        return "ok"

    result = await execute_with_retries(op, policy=RetryPolicy(max_attempts=3))
    assert result == "ok"
    assert calls["n"] == 1


async def test_transient_failure_retries_then_succeeds() -> None:
    attempts = {"n": 0}
    sleeper = FakeSleeper()

    async def op() -> int:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise TransientProviderError("http_503")
        return 42

    result = await execute_with_retries(op, policy=RetryPolicy(max_attempts=3), sleep=sleeper)
    assert result == 42
    assert attempts["n"] == 3
    assert len(sleeper.calls) == 2
    # Exponential growth with full jitter → within (0, cap] bounds.
    assert all(0 < d <= RetryPolicy().max_delay_s for d in sleeper.calls)


async def test_exhausted_transient_failures_map_to_domain_error() -> None:
    sleeper = FakeSleeper()

    async def op() -> int:
        raise TransientProviderError("timeout")

    with pytest.raises(AiUnavailableError):
        await execute_with_retries(op, policy=RetryPolicy(max_attempts=2), sleep=sleeper)
    assert len(sleeper.calls) == 1  # bounded: never retries forever


async def test_rate_limited_maps_to_429_domain_error() -> None:
    async def op() -> int:
        raise TransientProviderError("rate_limited")

    with pytest.raises(AiRateLimitedError):
        await execute_with_retries(op, policy=RetryPolicy(max_attempts=1))


async def test_retry_after_is_honored_when_larger_than_backoff() -> None:
    sleeper = FakeSleeper()

    async def op() -> int:
        raise TransientProviderError("rate_limited", retry_after_s=5.0)

    policy = RetryPolicy(max_attempts=2, base_delay_s=0.1, max_delay_s=8.0)
    with pytest.raises(AiRateLimitedError):
        await execute_with_retries(op, policy=policy, sleep=sleeper)
    assert sleeper.calls and sleeper.calls[0] >= 5.0


async def test_permanent_failure_fails_fast_without_retry() -> None:
    attempts = {"n": 0}

    async def op() -> int:
        attempts["n"] += 1
        raise PermanentProviderError("http_401")

    with pytest.raises(AiUnavailableError):
        await execute_with_retries(op, policy=RetryPolicy(max_attempts=4))
    assert attempts["n"] == 1


# --------------------------------------------------------------------- breaker


async def test_breaker_opens_after_threshold_and_short_circuits() -> None:
    breaker = CircuitBreaker(failure_threshold=3, open_seconds=60.0)

    async def fail() -> int:
        raise PermanentProviderError("boom")

    for _ in range(3):
        with pytest.raises(AiUnavailableError):
            await execute_with_retries(fail, policy=RetryPolicy(max_attempts=1), breaker=breaker)
    assert breaker.state is BreakerState.OPEN

    calls = {"n": 0}

    async def would_succeed() -> int:
        calls["n"] += 1
        return 1

    # While open: short-circuits locally without executing the operation.
    with pytest.raises(AiUnavailableError):
        await execute_with_retries(
            would_succeed, policy=RetryPolicy(max_attempts=1), breaker=breaker
        )
    assert calls["n"] == 0


async def test_breaker_half_open_allows_single_probe_and_recovers() -> None:
    breaker = CircuitBreaker(failure_threshold=1, open_seconds=0.0)

    async def fail() -> int:
        raise PermanentProviderError("boom")

    with pytest.raises(AiUnavailableError):
        await execute_with_retries(fail, policy=RetryPolicy(max_attempts=1), breaker=breaker)
    assert breaker.state is BreakerState.HALF_OPEN

    async def succeed() -> str:
        return "back"

    assert (
        await execute_with_retries(succeed, policy=RetryPolicy(max_attempts=1), breaker=breaker)
        == "back"
    )
    assert breaker.state is BreakerState.CLOSED


async def test_breaker_acquire_respects_open_state() -> None:
    breaker = CircuitBreaker(failure_threshold=1, open_seconds=60.0)
    await breaker.record_failure()
    with pytest.raises(AiUnavailableError):
        await breaker.acquire()


def test_retry_policy_validation() -> None:
    from vepna.ai.resilience import RETRYABLE_STATUS_CODES

    assert 429 in RETRYABLE_STATUS_CODES
    assert 529 in RETRYABLE_STATUS_CODES
    assert 401 not in RETRYABLE_STATUS_CODES  # auth errors are never retried


def test_retry_policy_rejects_invalid_bounds() -> None:
    with pytest.raises(ValueError):
        RetryPolicy(max_attempts=0)
    with pytest.raises(ValueError):
        RetryPolicy(base_delay_s=-1)
    with pytest.raises(ValueError):
        RetryPolicy(base_delay_s=2, max_delay_s=1)


async def test_sleep_signature_compatible_with_asyncio() -> None:
    # Guard against signature drift if asyncio.sleep is used directly.
    await asyncio.sleep(0)
