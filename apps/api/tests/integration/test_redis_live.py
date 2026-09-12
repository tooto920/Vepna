"""Live Redis gate for the production login throttling path."""

import os
from uuid import uuid4

import pytest
from fastapi import Request
from redis.asyncio import Redis

from vepna import rate_limit
from vepna.ai import limits as ai_limits
from vepna.ai.errors import AiQuotaExceededError, AiRateLimitedError
from vepna.config import Settings
from vepna.errors import RateLimitError

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_redis_backed_login_limit_is_shared_and_enforced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    if not redis_url:
        pytest.skip("VEPNA_REDIS_URL is not configured")

    unique = uuid4().hex
    email = f"rate-limit-{unique}@example.test"
    ip = f"test-{unique}"
    settings = Settings(
        environment="test",
        redis_url=redis_url,
        login_ip_limit_per_hour=2,
        login_account_limit_per_hour=2,
    )
    monkeypatch.setattr(rate_limit, "get_settings", lambda: settings)
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/auth/login",
            "headers": [],
            "query_string": b"",
            "client": (ip, 1234),
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )
    client = Redis.from_url(redis_url, decode_responses=True)
    ip_key = f"vepna:ratelimit:login:ip:{ip}"
    account_key = rate_limit._account_key(email)
    try:
        assert await client.ping()
        await client.delete(ip_key, account_key)
        await rate_limit.enforce_login_rate_limit(request, email)
        await rate_limit.enforce_login_rate_limit(request, email)
        with pytest.raises(RateLimitError):
            await rate_limit.enforce_login_rate_limit(request, email)
        assert int(await client.get(ip_key) or 0) == 3
        assert int(await client.get(account_key) or 0) == 3
    finally:
        await client.delete(ip_key, account_key)
        await client.aclose()
        await rate_limit.close_rate_limiter(redis_url)


@pytest.mark.asyncio
async def test_redis_backed_ai_quota_and_concurrency_are_shared(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    if not redis_url:
        pytest.skip("VEPNA_REDIS_URL is not configured")

    organization_id, first_user, second_user = uuid4(), uuid4(), uuid4()
    settings = Settings(
        environment="test",
        redis_url=redis_url,
        ai_enabled=True,
        ai_user_limit_per_hour=2,
        ai_org_limit_per_day=10,
        ai_org_concurrent_limit=1,
    )
    monkeypatch.setattr(ai_limits, "get_settings", lambda: settings)
    client = Redis.from_url(redis_url, decode_responses=True)
    keys = (
        f"vepna:ratelimit:ai:user:{first_user}:hour",
        f"vepna:ratelimit:ai:user:{second_user}:hour",
        f"vepna:ratelimit:ai:org:{organization_id}:day",
        f"vepna:concurrency:ai:org:{organization_id}",
    )
    try:
        await client.delete(*keys)
        first = await ai_limits.acquire_ai_request_lease(
            organization_id=organization_id,
            user_id=first_user,
        )
        with pytest.raises(AiRateLimitedError):
            await ai_limits.acquire_ai_request_lease(
                organization_id=organization_id,
                user_id=second_user,
            )
        await first.release()
        second = await ai_limits.acquire_ai_request_lease(
            organization_id=organization_id,
            user_id=second_user,
        )
        await second.release()
        with pytest.raises(AiQuotaExceededError):
            await ai_limits.acquire_ai_request_lease(
                organization_id=organization_id,
                user_id=second_user,
            )
    finally:
        await client.delete(*keys)
        await client.aclose()
        await ai_limits.close_ai_limiter(redis_url)
