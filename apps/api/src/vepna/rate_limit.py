"""Redis-backed authentication throttling with a safe development fallback."""

from __future__ import annotations

import hashlib
import time
from asyncio import Lock
from collections import deque
from functools import lru_cache
from typing import cast

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from vepna.config import get_settings
from vepna.errors import RateLimitError, ServiceUnavailableError
from vepna.logging import get_logger

logger = get_logger(__name__)
_WINDOW_SECONDS = 60 * 60
_MAX_LOCAL_KEYS = 10_000
_local_attempts: dict[str, deque[float]] = {}
_local_lock = Lock()


@lru_cache(maxsize=1)
def _redis_client(url: str) -> Redis:
    return cast(
        Redis,
        Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        ),
    )


def _subject_key(scope: str, subject: str) -> str:
    digest = hashlib.sha256(subject.encode("utf-8")).hexdigest()
    return f"vepna:ratelimit:{scope}:account:{digest}"


def _account_key(email: str) -> str:
    """Compatibility helper used by deterministic login integration tests."""
    return _subject_key("login", email)


async def _enforce_local_rate_limit(
    ip_key: str,
    account_key: str,
    *,
    ip_limit: int,
    account_limit: int,
) -> None:
    """Bounded, process-local fallback for development and tests only.

    It prevents an absent local Redis service from turning throttling off
    completely, but deliberately is not used as a production substitute: its
    counters are neither shared between workers nor durable across restarts.
    """
    now = time.monotonic()
    cutoff = now - _WINDOW_SECONDS
    async with _local_lock:
        for key in (ip_key, account_key):
            attempts = _local_attempts.setdefault(key, deque())
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            attempts.append(now)

        while len(_local_attempts) > _MAX_LOCAL_KEYS:
            _local_attempts.pop(next(iter(_local_attempts)))

        ip_count = len(_local_attempts.get(ip_key, ()))
        account_count = len(_local_attempts.get(account_key, ()))
    if ip_count > ip_limit or account_count > account_limit:
        raise RateLimitError()


async def reset_local_rate_limiter() -> None:
    """Clear process-local counters (used by deterministic tests)."""
    async with _local_lock:
        _local_attempts.clear()


async def _enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    subject: str,
    ip_limit: int,
    account_limit: int,
) -> None:
    """Limit both source IP and a hashed subject in one Redis transaction.

    In dev/test an unavailable Redis instance falls back to bounded in-process
    counters. Production fails closed with 503 rather than silently removing a
    brute-force control.
    """
    settings = get_settings()
    ip = (request.client.host if request.client else "unknown")[:128]
    ip_key = f"vepna:ratelimit:{scope}:ip:{ip}"
    account_key = _subject_key(scope, subject)
    client = _redis_client(settings.redis_url)
    try:
        async with client.pipeline(transaction=True) as pipeline:
            pipeline.incr(ip_key)
            pipeline.expire(ip_key, _WINDOW_SECONDS)
            pipeline.incr(account_key)
            pipeline.expire(account_key, _WINDOW_SECONDS)
            ip_count, _, account_count, _ = await pipeline.execute()
    except RedisError as exc:
        logger.warning(
            "security_rate_limit_unavailable",
            scope=scope,
            error_type=type(exc).__name__,
            fallback="fail_closed" if settings.is_production else "process_local",
        )
        if settings.is_production:
            raise ServiceUnavailableError("Přihlášení je dočasně nedostupné.") from exc
        await _enforce_local_rate_limit(
            ip_key,
            account_key,
            ip_limit=ip_limit,
            account_limit=account_limit,
        )
        return

    if int(ip_count) > ip_limit or int(account_count) > account_limit:
        raise RateLimitError()


async def enforce_login_rate_limit(request: Request, email: str) -> None:
    settings = get_settings()
    await _enforce_rate_limit(
        request,
        scope="login",
        subject=email,
        ip_limit=settings.login_ip_limit_per_hour,
        account_limit=settings.login_account_limit_per_hour,
    )


async def enforce_sensitive_action_rate_limit(
    request: Request, *, scope: str, subject: str
) -> None:
    """Throttle activation and password verification without logging identity."""
    settings = get_settings()
    await _enforce_rate_limit(
        request,
        scope=scope,
        subject=subject,
        ip_limit=settings.sensitive_action_ip_limit_per_hour,
        account_limit=settings.sensitive_action_account_limit_per_hour,
    )


async def close_rate_limiter(redis_url: str | None = None) -> None:
    if _redis_client.cache_info().currsize == 0:
        return
    redis_client = _redis_client(redis_url or get_settings().redis_url)
    await redis_client.aclose()
    _redis_client.cache_clear()
