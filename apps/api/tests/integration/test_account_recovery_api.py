"""Live password recovery through FastAPI, PostgreSQL RLS and Redis."""

import os
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis

from vepna import db, rate_limit
from vepna.account_security import privacy_hash
from vepna.app import create_app
from vepna.config import Settings, get_settings
from vepna.emailing import MemoryEmailProvider, get_email_provider, reset_email_provider

pytestmark = pytest.mark.integration


def _login(client: TestClient, email: str, password: str) -> int:
    return client.post(
        "/auth/login",
        headers={"Origin": "http://localhost:3000"},
        json={
            "email": email,
            "password": password,
            "organization_slug": "vepna-demo",
        },
    ).status_code


@pytest.mark.asyncio
async def test_password_reset_is_anti_enumerating_one_time_and_revokes_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    demo_password = os.environ.get("VEPNA_DEV_SEED_PASSWORD")
    if not runtime_url or not redis_url or not demo_password:
        pytest.skip("Live PostgreSQL, Redis and the development seed password are required")
    monkeypatch.setenv("VEPNA_ENVIRONMENT", "test")
    monkeypatch.setenv("VEPNA_DATABASE_URL", runtime_url)
    monkeypatch.setenv("VEPNA_REDIS_URL", redis_url)
    monkeypatch.setenv("VEPNA_EMAIL_PROVIDER", "memory")
    get_settings.cache_clear()
    reset_email_provider()
    db.get_engine.cache_clear()
    db._get_sessionmaker.cache_clear()

    from scripts.seed_dev import seed

    await seed()
    email = "student@demo.vepna.local"
    new_password = "Recovery-live-safe-2026!"
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.delete(
        "vepna:ratelimit:password-reset-request:ip:testclient",
        "vepna:ratelimit:password-reset-complete:ip:testclient",
        rate_limit._subject_key("password-reset-request", privacy_hash(email)),
    )
    app = create_app(Settings(environment="test", database_url=runtime_url, redis_url=redis_url))
    try:
        with TestClient(app) as active_session:
            assert _login(active_session, email, demo_password) == 200
            stale_cookies = dict(active_session.cookies)

        with TestClient(app) as public:
            unknown = public.post(
                "/auth/password-reset/request",
                headers={"Origin": "http://localhost:3000"},
                json={"email": "unknown-account@example.test"},
            )
            real = public.post(
                "/auth/password-reset/request",
                headers={"Origin": "http://localhost:3000"},
                json={"email": email},
            )
            assert unknown.status_code == real.status_code == 202
            assert unknown.json() == real.json()
            provider = get_email_provider()
            assert isinstance(provider, MemoryEmailProvider)
            assert len(provider.messages) == 1
            match = re.search(r"https?://\S+/reset-password#[^\s]+", provider.messages[0].text)
            assert match is not None
            fragment = parse_qs(urlsplit(match.group(0)).fragment)
            payload = {
                "organization_slug": fragment["org"][0],
                "token": fragment["token"][0],
                "password": new_password,
            }
            completed = public.post(
                "/auth/password-reset/complete",
                headers={"Origin": "http://localhost:3000"},
                json=payload,
            )
            assert completed.status_code == 200, completed.text
            assert completed.json()["revoked_count"] >= 1
            assert (
                public.post(
                    "/auth/password-reset/complete",
                    headers={"Origin": "http://localhost:3000"},
                    json=payload,
                ).status_code
                == 400
            )

        with TestClient(app) as stale:
            for name, value in stale_cookies.items():
                stale.cookies.set(name, value)
            assert stale.get("/auth/me").status_code == 401
        with TestClient(app) as login:
            assert _login(login, email, demo_password) == 401
            assert _login(login, email, new_password) == 200
    finally:
        await seed()
        await redis.aclose()
        await db.dispose_engine()
        db.get_engine.cache_clear()
        db._get_sessionmaker.cache_clear()
        get_settings.cache_clear()
        reset_email_provider()
