"""Real PostgreSQL pagination gate for a school-sized member directory."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from vepna import db, rate_limit
from vepna.app import create_app
from vepna.auth import hash_password
from vepna.config import Settings, get_settings

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_member_directory_is_bounded_at_realistic_school_volume(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    migration_url = os.environ.get("MIGRATE_DATABASE_URL")
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    if not runtime_url or not migration_url or not redis_url:
        pytest.skip("Live PostgreSQL and Redis are required")

    suffix = uuid4().hex[:10]
    organization_id = uuid4()
    admin_id = uuid4()
    email = f"volume-admin-{suffix}@example.test"
    password = f"Volume-safe-{suffix}-A1!"
    student_ids = [uuid4() for _ in range(300)]
    owner = create_async_engine(migration_url, pool_pre_ping=True)
    redis = Redis.from_url(redis_url, decode_responses=True)

    monkeypatch.setenv("VEPNA_ENVIRONMENT", "test")
    monkeypatch.setenv("VEPNA_DATABASE_URL", runtime_url)
    monkeypatch.setenv("VEPNA_REDIS_URL", redis_url)
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._get_sessionmaker.cache_clear()
    await redis.delete(
        "vepna:ratelimit:login:ip:testclient",
        rate_limit._account_key(email),
    )

    now = datetime.now(UTC)
    try:
        async with owner.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO organizations (id, name, slug) "
                    "VALUES (:id, 'Volume school', :slug)"
                ),
                {"id": organization_id, "slug": f"volume-{suffix}"},
            )
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, display_name) "
                    "VALUES (:id, :email, :password_hash, 'Volume Admin')"
                ),
                {"id": admin_id, "email": email, "password_hash": hash_password(password)},
            )
            await connection.execute(
                text(
                    "INSERT INTO memberships "
                    "(organization_id, user_id, role, activated_at) "
                    "VALUES (:org, :user, 'SCHOOL_ADMIN', :activated_at)"
                ),
                {"org": organization_id, "user": admin_id, "activated_at": now},
            )

        app = create_app(
            Settings(environment="test", database_url=runtime_url, redis_url=redis_url)
        )
        with TestClient(app) as client:
            logged_in = client.post(
                "/auth/login",
                headers={"Origin": "http://localhost:3000"},
                json={
                    "email": email,
                    "password": password,
                    "organization_slug": f"volume-{suffix}",
                },
            )
            assert logged_in.status_code == 200

            empty = client.get("/admin/members", params={"q": "No such member"})
            assert empty.status_code == 200
            assert empty.json()["total"] == 0

            initial = client.get("/admin/members", params={"limit": 30})
            assert initial.json()["total"] == 1
            assert len(initial.json()["items"]) == 1

            async with owner.begin() as connection:
                await connection.execute(
                    text(
                        "INSERT INTO users (id, email, password_hash, display_name) "
                        "VALUES (:id, :email, 'unused', :display_name)"
                    ),
                    [
                        {
                            "id": user_id,
                            "email": f"volume-{index:04d}-{suffix}@example.test",
                            "display_name": f"Volume Student {index:04d}",
                        }
                        for index, user_id in enumerate(student_ids)
                    ],
                )
                await connection.execute(
                    text(
                        "INSERT INTO memberships "
                        "(organization_id, user_id, role, activated_at) "
                        "VALUES (:org, :user, 'STUDENT', :activated_at)"
                    ),
                    [
                        {
                            "org": organization_id,
                            "user": user_id,
                            "activated_at": now,
                        }
                        for user_id in student_ids
                    ],
                )

            page_30 = client.get("/admin/members", params={"limit": 30})
            assert page_30.status_code == 200
            assert page_30.json()["total"] == 301
            assert len(page_30.json()["items"]) == 30

            page_100 = client.get("/admin/members", params={"limit": 100, "offset": 30})
            assert page_100.status_code == 200
            assert len(page_100.json()["items"]) == 100

            final_page = client.get("/admin/members", params={"limit": 200, "offset": 230})
            assert final_page.status_code == 200
            assert len(final_page.json()["items"]) == 71

            one = client.get("/admin/members", params={"q": "Volume Student 0299"})
            assert one.status_code == 200
            assert one.json()["total"] == 1
            assert one.json()["items"][0]["display_name"] == "Volume Student 0299"
    finally:
        await redis.delete(
            "vepna:ratelimit:login:ip:testclient",
            rate_limit._account_key(email),
        )
        await redis.aclose()
        async with owner.begin() as connection:
            await connection.execute(
                text("DELETE FROM sessions WHERE organization_id = :org"),
                {"org": organization_id},
            )
            await connection.execute(
                text("DELETE FROM audit_logs WHERE organization_id = :org"),
                {"org": organization_id},
            )
            await connection.execute(
                text("DELETE FROM memberships WHERE organization_id = :org"),
                {"org": organization_id},
            )
            await connection.execute(
                text("DELETE FROM organizations WHERE id = :org"),
                {"org": organization_id},
            )
            await connection.execute(
                text("DELETE FROM users WHERE id = ANY(:ids)"),
                {"ids": [admin_id, *student_ids]},
            )
        await owner.dispose()
        await db.dispose_engine()
        db.get_engine.cache_clear()
        db._get_sessionmaker.cache_clear()
        get_settings.cache_clear()
