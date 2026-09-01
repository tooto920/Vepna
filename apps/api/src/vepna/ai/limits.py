"""Redis-backed AI quotas and cross-worker concurrency leases.

Local development has a bounded process-local fallback so the rest of Vepna
remains demonstrable without Redis. Production fails closed: running unlimited
inference because the shared limiter is unavailable would be unsafe.
"""

from __future__ import annotations

import time
from asyncio import Lock
from collections import deque
from collections.abc import Awaitable
from dataclasses import dataclass
from functools import lru_cache
from typing import cast
from uuid import UUID, uuid4

from redis.asyncio import Redis
from redis.exceptions import RedisError

from vepna.ai.errors import AiQuotaExceededError, AiRateLimitedError
from vepna.config import get_settings
from vepna.errors import ServiceUnavailableError
from vepna.logging import get_logger

logger = get_logger(__name__)

_HOUR_SECONDS = 60 * 60
_DAY_SECONDS = 24 * _HOUR_SECONDS
_MAX_LOCAL_KEYS = 10_000
_local_requests: dict[str, deque[float]] = {}
_local_concurrency: dict[str, int] = {}
_local_lock = Lock()

_ACQUIRE_LEASE_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local expires = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, '-inf', now)
if redis.call('ZCARD', key) >= limit then
  return 0
end
redis.call('ZADD', key, expires, member)
redis.call('EXPIRE', key, math.ceil(expires - now))
return 1
"""


@lru_cache(maxsize=1)
def _redis_client(url: str) -> Redis:
    return cast(
        Redis,
        Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=0.75,
            socket_timeout=0.75,
        ),
    )


@dataclass(slots=True)
class AiRequestLease:
    """One acquired organization concurrency slot; release is idempotent."""

    redis_client: Redis | None
    redis_key: str
    member: str
    local_key: str | None = None
    _released: bool = False

    async def release(self) -> None:
        if self._released:
            return
        self._released = True
        if self.redis_client is not None:
            try:
                await self.redis_client.zrem(self.redis_key, self.member)
            except RedisError as exc:
                logger.warning("ai_concurrency_release_failed", error_type=type(exc).__name__)
            return
        if self.local_key is not None:
            async with _local_lock:
                remaining = max(0, _local_concurrency.get(self.local_key, 0) - 1)
                if remaining:
                    _local_concurrency[self.local_key] = remaining
                else:
                    _local_concurrency.pop(self.local_key, None)


async def acquire_ai_request_lease(
    *,
    organization_id: UUID,
    user_id: UUID,
) -> AiRequestLease:
    """Consume request allowances and acquire one shared concurrency slot."""
    settings = get_settings()
    user_key = f"vepna:ratelimit:ai:user:{user_id}:hour"
    org_key = f"vepna:ratelimit:ai:org:{organization_id}:day"
    concurrency_key = f"vepna:concurrency:ai:org:{organization_id}"
    member = uuid4().hex
    lease_seconds = int(settings.ai_request_timeout_s) + 30
    client = _redis_client(settings.redis_url)
    try:
        async with client.pipeline(transaction=True) as pipeline:
            pipeline.incr(user_key)
            pipeline.expire(user_key, _HOUR_SECONDS)
            pipeline.incr(org_key)
            pipeline.expire(org_key, _DAY_SECONDS)
            user_count, _, org_count, _ = await pipeline.execute()
        if (
            int(user_count) > settings.ai_user_limit_per_hour
            or int(org_count) > settings.ai_org_limit_per_day
        ):
            logger.info(
                "ai_quota_rejected",
                organization_id=str(organization_id),
                user_id=str(user_id),
            )
            raise AiQuotaExceededError()
        now = int(time.time())
        acquired = await cast(
            Awaitable[object],
            client.eval(
                _ACQUIRE_LEASE_SCRIPT,
                1,
                concurrency_key,
                str(now),
                str(now + lease_seconds),
                str(settings.ai_org_concurrent_limit),
                member,
            ),
        )
        if acquired not in (1, "1", b"1"):
            raise AiRateLimitedError(
                "AI právě využívá příliš mnoho uživatelů. Zkuste to za chvíli."
            )
        return AiRequestLease(
            redis_client=client,
            redis_key=concurrency_key,
            member=member,
        )
    except (AiQuotaExceededError, AiRateLimitedError):
        raise
    except RedisError as exc:
        logger.warning(
            "ai_limiter_unavailable",
            error_type=type(exc).__name__,
            fallback="fail_closed" if settings.is_production else "process_local",
        )
        if settings.is_production:
            raise ServiceUnavailableError("AI Tutor je dočasně nedostupný.") from exc
        return await _acquire_local(
            user_key=user_key,
            org_key=org_key,
            concurrency_key=concurrency_key,
            member=member,
            user_limit=settings.ai_user_limit_per_hour,
            org_limit=settings.ai_org_limit_per_day,
            concurrent_limit=settings.ai_org_concurrent_limit,
        )


async def _acquire_local(
    *,
    user_key: str,
    org_key: str,
    concurrency_key: str,
    member: str,
    user_limit: int,
    org_limit: int,
    concurrent_limit: int,
) -> AiRequestLease:
    now = time.monotonic()
    async with _local_lock:
        user_requests = _local_requests.setdefault(user_key, deque())
        org_requests = _local_requests.setdefault(org_key, deque())
        while user_requests and user_requests[0] <= now - _HOUR_SECONDS:
            user_requests.popleft()
        while org_requests and org_requests[0] <= now - _DAY_SECONDS:
            org_requests.popleft()
        user_requests.append(now)
        org_requests.append(now)
        while len(_local_requests) > _MAX_LOCAL_KEYS:
            _local_requests.pop(next(iter(_local_requests)))
        if len(user_requests) > user_limit or len(org_requests) > org_limit:
            raise AiQuotaExceededError()
        current = _local_concurrency.get(concurrency_key, 0)
        if current >= concurrent_limit:
            raise AiRateLimitedError(
                "AI právě využívá příliš mnoho uživatelů. Zkuste to za chvíli."
            )
        _local_concurrency[concurrency_key] = current + 1
    return AiRequestLease(
        redis_client=None,
        redis_key=concurrency_key,
        member=member,
        local_key=concurrency_key,
    )


async def reset_local_ai_limits() -> None:
    async with _local_lock:
        _local_requests.clear()
        _local_concurrency.clear()


async def close_ai_limiter(redis_url: str | None = None) -> None:
    if _redis_client.cache_info().currsize == 0:
        return
    client = _redis_client(redis_url or get_settings().redis_url)
    await client.aclose()
    _redis_client.cache_clear()
