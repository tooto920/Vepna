from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError

from vepna.ai import limits
from vepna.ai.errors import AiQuotaExceededError, AiRateLimitedError
from vepna.config import Settings
from vepna.errors import ServiceUnavailableError


class _BrokenPipeline:
    async def __aenter__(self) -> "_BrokenPipeline":
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    def incr(self, _key: str) -> "_BrokenPipeline":
        return self

    def expire(self, _key: str, _seconds: int) -> "_BrokenPipeline":
        return self

    async def execute(self) -> list[object]:
        raise ConnectionError("redis unavailable")


class _BrokenRedis:
    def pipeline(self, *, transaction: bool) -> _BrokenPipeline:
        assert transaction is True
        return _BrokenPipeline()


@pytest.mark.asyncio
async def test_production_ai_quota_fails_closed_without_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        limits,
        "get_settings",
        lambda: Settings(environment="production", ai_enabled=True, ai_provider="ollama"),
    )
    monkeypatch.setattr(limits, "_redis_client", lambda _url: _BrokenRedis())

    with pytest.raises(ServiceUnavailableError):
        await limits.acquire_ai_request_lease(
            organization_id=uuid4(),
            user_id=uuid4(),
        )


@pytest.mark.asyncio
async def test_development_fallback_enforces_user_quota(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        limits,
        "get_settings",
        lambda: Settings(
            environment="test",
            ai_enabled=True,
            ai_user_limit_per_hour=1,
            ai_org_limit_per_day=10,
        ),
    )
    monkeypatch.setattr(limits, "_redis_client", lambda _url: _BrokenRedis())
    await limits.reset_local_ai_limits()
    organization_id, user_id = uuid4(), uuid4()

    lease = await limits.acquire_ai_request_lease(
        organization_id=organization_id,
        user_id=user_id,
    )
    await lease.release()
    with pytest.raises(AiQuotaExceededError):
        await limits.acquire_ai_request_lease(
            organization_id=organization_id,
            user_id=user_id,
        )
    await limits.reset_local_ai_limits()


@pytest.mark.asyncio
async def test_development_concurrency_lease_is_bounded_and_releasable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        limits,
        "get_settings",
        lambda: Settings(
            environment="test",
            ai_enabled=True,
            ai_user_limit_per_hour=10,
            ai_org_limit_per_day=10,
            ai_org_concurrent_limit=1,
        ),
    )
    monkeypatch.setattr(limits, "_redis_client", lambda _url: _BrokenRedis())
    await limits.reset_local_ai_limits()
    organization_id = uuid4()

    first = await limits.acquire_ai_request_lease(
        organization_id=organization_id,
        user_id=uuid4(),
    )
    with pytest.raises(AiRateLimitedError):
        await limits.acquire_ai_request_lease(
            organization_id=organization_id,
            user_id=uuid4(),
        )
    await first.release()
    second = await limits.acquire_ai_request_lease(
        organization_id=organization_id,
        user_id=uuid4(),
    )
    await second.release()
    await second.release()
    await limits.reset_local_ai_limits()
