import pytest
from fastapi import Request
from redis.exceptions import ConnectionError

from vepna import rate_limit
from vepna.config import Settings
from vepna.errors import RateLimitError, ServiceUnavailableError


class _Pipeline:
    def __init__(self, result: list[object] | Exception) -> None:
        self.result = result

    async def __aenter__(self) -> "_Pipeline":
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    def incr(self, _key: str) -> "_Pipeline":
        return self

    def expire(self, _key: str, _seconds: int) -> "_Pipeline":
        return self

    async def execute(self) -> list[object]:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class _Redis:
    def __init__(self, result: list[object] | Exception) -> None:
        self.result = result

    def pipeline(self, *, transaction: bool) -> _Pipeline:
        assert transaction is True
        return _Pipeline(self.result)


def _request() -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/auth/login",
            "headers": [],
            "client": ("127.0.0.1", 1234),
            "query_string": b"",
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )


@pytest.mark.asyncio
async def test_login_rate_limit_blocks_ip_or_account_threshold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rate_limit, "get_settings", lambda: Settings(environment="test"))
    monkeypatch.setattr(rate_limit, "_redis_client", lambda _url: _Redis([21, True, 1, True]))

    with pytest.raises(RateLimitError):
        await rate_limit.enforce_login_rate_limit(_request(), "student@example.com")


@pytest.mark.asyncio
async def test_production_fails_closed_when_redis_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rate_limit, "get_settings", lambda: Settings(environment="production"))
    monkeypatch.setattr(
        rate_limit,
        "_redis_client",
        lambda _url: _Redis(ConnectionError("connection refused")),
    )

    with pytest.raises(ServiceUnavailableError):
        await rate_limit.enforce_login_rate_limit(_request(), "student@example.com")


@pytest.mark.asyncio
async def test_development_fallback_still_blocks_repeated_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        environment="test",
        login_ip_limit_per_hour=2,
        login_account_limit_per_hour=2,
    )
    monkeypatch.setattr(rate_limit, "get_settings", lambda: settings)
    monkeypatch.setattr(
        rate_limit,
        "_redis_client",
        lambda _url: _Redis(ConnectionError("connection refused")),
    )
    await rate_limit.reset_local_rate_limiter()

    await rate_limit.enforce_login_rate_limit(_request(), "student@example.com")
    await rate_limit.enforce_login_rate_limit(_request(), "student@example.com")
    with pytest.raises(RateLimitError):
        await rate_limit.enforce_login_rate_limit(_request(), "student@example.com")

    await rate_limit.reset_local_rate_limiter()
