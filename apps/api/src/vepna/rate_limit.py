"""Redis-backed authentication throttling with a safe development fallback."""

from __future__ import annotations

import hashlib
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


def _account_key(email: str) -> str:
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()
    return f"vepna:ratelimit:login:account:{digest}"


async def enforce_login_rate_limit(request: Request, email: str) -> None:
    """Limit both source IP and account attempts in one Redis transaction.

    In dev/test a missing Redis instance is logged and authentication remains
    usable. Production fails closed with 503 rather than silently removing a
    brute-force control.
    """
    settings = get_settings()
    ip = (request.client.host if request.client else "unknown")[:128]
    ip_key = f"vepna:ratelimit:login:ip:{ip}"
    account_key = _account_key(email)
    client = _redis_client(settings.redis_url)
    try:
        async with client.pipeline(transaction=True) as pipeline:
            pipeline.incr(ip_key)
            pipeline.expire(ip_key, _WINDOW_SECONDS)
            pipeline.incr(account_key)
            pipeline.expire(account_key, _WINDOW_SECONDS)
            ip_count, _, account_count, _ = await pipeline.execute()
    except RedisError as exc:
        logger.warning("login_rate_limit_unavailable", error_type=type(exc).__name__)
        if settings.is_production:
            raise ServiceUnavailableError("Přihlášení je dočasně nedostupné.") from exc
        return

    if (
        int(ip_count) > settings.login_ip_limit_per_hour
        or int(account_count) > settings.login_account_limit_per_hour
    ):
        raise RateLimitError()


async def close_rate_limiter(redis_url: str | None = None) -> None:
    if _redis_client.cache_info().currsize == 0:
        return
    redis_client = _redis_client(redis_url or get_settings().redis_url)
    await redis_client.aclose()
    _redis_client.cache_clear()
