"""Live two-door Operations HQ authorization and platform RLS."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

import pyotp
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from vepna import db, rate_limit
from vepna.app import create_app
from vepna.auth import hash_password
from vepna.config import Settings, get_settings

pytestmark = pytest.mark.integration


def _csrf(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("vepna_csrf")
    assert token
    return {"Origin": "http://localhost:3000", "X-CSRF-Token": token}


def _login(
    client: TestClient, email: str, password: str, *, platform_only: bool = False
) -> dict[str, object]:
    payload: dict[str, object] = {"email": email, "password": password}
    if not platform_only:
        payload["organization_slug"] = "vepna-demo"
    response = client.post(
        "/auth/login",
        headers={"Origin": "http://localhost:3000"},
        json=payload,
    )
    assert response.status_code == 200, response.text
    return response.json()


@contextmanager
def _cookie_session(client: TestClient, cookies: dict[str, str]) -> Iterator[TestClient]:
    previous = dict(client.cookies)
    client.cookies.clear()
    client.cookies.update(cookies)
    try:
        yield client
    finally:
        client.cookies.clear()
        client.cookies.update(previous)


async def _clear_limits(redis_url: str, emails: tuple[str, ...]) -> None:
    redis = Redis.from_url(redis_url, decode_responses=True)
    keys = [
        "vepna:ratelimit:login:ip:testclient",
        "vepna:ratelimit:platform-reauth:ip:testclient",
        "vepna:ratelimit:platform-actions:ip:testclient",
    ]
    keys.extend(rate_limit._account_key(email) for email in emails)
    try:
        async for key in redis.scan_iter("vepna:ratelimit:platform-*:account:*"):
            keys.append(key)
        await redis.delete(*keys)
    finally:
        await redis.aclose()


@pytest.mark.asyncio
async def test_real_operations_hq_and_database_rls(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    migration_url = os.environ.get("MIGRATE_DATABASE_URL")
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    password = os.environ.get("VEPNA_DEV_SEED_PASSWORD")
    if not runtime_url or not migration_url or not redis_url or not password:
        pytest.skip("Live PostgreSQL, Redis, migrations and seed password are required")

    mfa_key = Fernet.generate_key().decode()
    monkeypatch.setenv("VEPNA_ENVIRONMENT", "dev")
    monkeypatch.setenv("VEPNA_DATABASE_URL", runtime_url)
    monkeypatch.setenv("VEPNA_REDIS_URL", redis_url)
    monkeypatch.setenv("VEPNA_DEV_SEED_PASSWORD", password)
    monkeypatch.setenv("VEPNA_MFA_ENCRYPTION_KEY", mfa_key)
    monkeypatch.setenv("VEPNA_PLATFORM_DEV_ACCESS", "true")
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._get_sessionmaker.cache_clear()

    from scripts.seed_dev import seed

    await seed()
    await _clear_limits(
        redis_url,
        (
            "admin@demo.vepna.local",
            "teacher@demo.vepna.local",
            "student@demo.vepna.local",
            "student2@demo.vepna.local",
        ),
    )
    settings = Settings(
        environment="dev",
        database_url=runtime_url,
        redis_url=redis_url,
        mfa_encryption_key=mfa_key,
        platform_dev_access=True,
    )
    app = create_app(settings)
    suffix = uuid4().hex[:10]
    foreign_org = uuid4()
    foreign_operator = uuid4()
    foreign_email = f"platform-foreign-{suffix}@example.test"
    own_credential = uuid4()
    foreign_credential = uuid4()
    own_challenge = uuid4()
    foreign_challenge = uuid4()
    admin_id: UUID | None = None
    owner = create_async_engine(migration_url, pool_pre_ping=True)
    runtime = create_async_engine(runtime_url, pool_pre_ping=True)

    try:
        async with owner.begin() as connection:
            await connection.execute(
                text(
                    "DELETE FROM platform_webauthn_challenges WHERE user_id = "
                    "(SELECT id FROM users WHERE email = 'admin@demo.vepna.local')"
                )
            )
            await connection.execute(
                text(
                    "DELETE FROM platform_credentials WHERE user_id = "
                    "(SELECT id FROM users WHERE email = 'admin@demo.vepna.local')"
                )
            )
            await connection.execute(
                text(
                    "DELETE FROM platform_mfa_factors WHERE user_id = "
                    "(SELECT id FROM users WHERE email = 'admin@demo.vepna.local')"
                )
            )
            await connection.execute(
                text(
                    "UPDATE platform_operators SET bootstrap_allowed = true, "
                    "bootstrap_completed_at = NULL WHERE user_id = "
                    "(SELECT id FROM users WHERE email = 'admin@demo.vepna.local')"
                )
            )
            await connection.execute(
                text("INSERT INTO organizations (id, name, slug) VALUES (:id, 'Foreign', :slug)"),
                {"id": foreign_org, "slug": f"platform-foreign-{suffix}"},
            )
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, display_name) "
                    "VALUES (:id, :email, :password_hash, 'Foreign Operator')"
                ),
                {
                    "id": foreign_operator,
                    "email": foreign_email,
                    "password_hash": hash_password(password),
                },
            )
            await connection.execute(
                text("INSERT INTO platform_operators (user_id) VALUES (:user)"),
                {"user": foreign_operator},
            )

        with TestClient(app) as client:
            teacher_actor = _login(client, "teacher@demo.vepna.local", password)
            teacher_id = UUID(str(teacher_actor["user_id"]))
            assert client.get("/platform/access").status_code == 403
            assert client.get("/platform/overview").status_code == 403
            assert client.get("/platform/credentials").status_code == 403

            client.cookies.clear()
            independent = _login(client, foreign_email, password, platform_only=True)
            assert independent["organization_id"] is None
            assert independent["role"] is None
            assert independent["platform_operator"] is True
            assert client.get("/platform/access").status_code == 200

            client.cookies.clear()
            actor = _login(client, "admin@demo.vepna.local", password, platform_only=True)
            admin_id = UUID(str(actor["user_id"]))
            assert actor["organization_id"] is None
            assert actor["role"] is None
            assert actor["platform_operator"] is True

            access = client.get("/platform/access")
            assert access.status_code == 200
            assert access.json()["elevated"] is False
            assert access.json()["development_access"] is True
            assert client.get("/platform/users").status_code == 403
            assert client.get("/platform/overview").status_code == 403

            assert (
                client.post("/platform/elevate", json={"current_password": password}).status_code
                == 403
            )
            assert (
                client.post(
                    "/platform/elevate",
                    headers={
                        "Origin": "https://attacker.invalid",
                        "X-CSRF-Token": client.cookies.get("vepna_csrf") or "",
                    },
                    json={"current_password": password},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/platform/elevate",
                    headers=_csrf(client),
                    json={"current_password": "definitely-wrong-password"},
                ).status_code
                == 401
            )

            primary = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": password},
            )
            assert primary.status_code == 200
            assert primary.json()["primary_verified"] is True
            assert primary.json()["elevated"] is False

            enrollment = client.post("/platform/mfa/enrollment", headers=_csrf(client))
            assert enrollment.status_code == 200
            secret = enrollment.json()["secret"]
            assert (
                client.post(
                    "/platform/mfa/enrollment/verify",
                    headers=_csrf(client),
                    json={"totp_code": "000000"},
                ).status_code
                == 401
            )
            verified = client.post(
                "/platform/mfa/enrollment/verify",
                headers=_csrf(client),
                json={"totp_code": pyotp.TOTP(secret).now()},
            )
            assert verified.status_code == 200
            recovery_code = verified.json()["recovery_codes"][0]

            unlocked = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": password, "recovery_code": recovery_code},
            )
            assert unlocked.status_code == 200
            assert unlocked.json()["elevated"] is True
            assert unlocked.json()["development_access"] is True
            assert (
                client.post(
                    "/platform/elevate",
                    headers=_csrf(client),
                    json={"current_password": password, "recovery_code": recovery_code},
                ).status_code
                == 401
            )

            users = client.get("/platform/users", params={"limit": 50})
            assert users.status_code == 200
            by_email = {item["email"]: item for item in users.json()["items"]}
            teacher_user_id = by_email["teacher@demo.vepna.local"]["id"]
            student_user_id = by_email["student@demo.vepna.local"]["id"]
            assert any(item["id"] == str(foreign_operator) for item in users.json()["items"])
            for route in (
                "/platform/overview",
                "/platform/organizations",
                "/platform/infrastructure",
                "/platform/security",
                "/platform/email",
                "/platform/sessions",
                "/platform/audit",
                "/platform/credentials",
            ):
                assert client.get(route).status_code == 200, route

            duplicate = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {"action": "REVOKE_SESSIONS", "target_user_id": student_user_id},
                        {"action": "REVOKE_SESSIONS", "target_user_id": student_user_id},
                    ]
                },
            )
            assert duplicate.status_code == 422
            forged_org = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "TERMINATE_MEMBERSHIP",
                            "target_user_id": teacher_user_id,
                            "organization_id": str(uuid4()),
                            "reason": "Forged organization selector",
                        }
                    ]
                },
            )
            assert forged_org.status_code == 404

            with _cookie_session(client, {}) as teacher_client:
                _login(teacher_client, "teacher@demo.vepna.local", password)
                teacher_cookies = dict(teacher_client.cookies)
            suspended = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "SUSPEND_USER",
                            "target_user_id": teacher_user_id,
                            "reason": "Live security test",
                        }
                    ]
                },
            )
            assert suspended.status_code == 200
            with _cookie_session(client, teacher_cookies) as teacher_client:
                assert teacher_client.get("/auth/me").status_code == 401
            assert (
                client.post(
                    "/platform/actions/apply",
                    headers=_csrf(client),
                    json={
                        "actions": [
                            {
                                "action": "REACTIVATE_USER",
                                "target_user_id": teacher_user_id,
                                "reason": "Live security test complete",
                            }
                        ]
                    },
                ).status_code
                == 200
            )
            audit_text = client.get("/platform/audit").text
            assert "platform.dev_access_used" in audit_text
            assert secret not in audit_text
            assert recovery_code not in audit_text

        assert admin_id is not None
        async with owner.begin() as connection:
            platform_session = await connection.scalar(
                text(
                    "SELECT id FROM sessions WHERE user_id = :user AND organization_id IS NULL "
                    "ORDER BY created_at DESC LIMIT 1"
                ),
                {"user": admin_id},
            )
            assert platform_session is not None
            foreign_platform_session = await connection.scalar(
                text(
                    "SELECT id FROM sessions WHERE user_id = :user AND organization_id IS NULL "
                    "ORDER BY created_at DESC LIMIT 1"
                ),
                {"user": foreign_operator},
            )
            assert foreign_platform_session is not None
            for credential_id, user_id, raw_id in (
                (own_credential, admin_id, b"own-platform-credential"),
                (foreign_credential, foreign_operator, b"foreign-platform-credential"),
            ):
                await connection.execute(
                    text(
                        "INSERT INTO platform_credentials "
                        "(id, user_id, credential_id, public_key, device_type, name) "
                        "VALUES (:id, :user, :credential, :public_key, 'single_device', 'RLS test')"
                    ),
                    {
                        "id": credential_id,
                        "user": user_id,
                        "credential": raw_id,
                        "public_key": b"test-public-key",
                    },
                )
            for challenge_id, user_id, session_id in (
                (own_challenge, admin_id, platform_session),
                (foreign_challenge, foreign_operator, foreign_platform_session),
            ):
                await connection.execute(
                    text(
                        "INSERT INTO platform_webauthn_challenges "
                        "(id, user_id, session_id, purpose, challenge, expires_at) "
                        "VALUES (:id, :user, :session, 'AUTHENTICATION', :challenge, "
                        "now() + interval '5 minutes')"
                    ),
                    {
                        "id": challenge_id,
                        "user": user_id,
                        "session": session_id,
                        "challenge": os.urandom(32),
                    },
                )

        async with runtime.connect() as connection:
            transaction = await connection.begin()
            await connection.execute(
                text("SELECT set_config('app.platform_operator_id', :id, true)"),
                {"id": str(teacher_id)},
            )
            assert int(await connection.scalar(text("SELECT count(*) FROM memberships")) or 0) == 0
            assert (
                int(await connection.scalar(text("SELECT count(*) FROM platform_credentials")) or 0)
                == 0
            )
            assert (
                int(
                    await connection.scalar(
                        text("SELECT count(*) FROM platform_webauthn_challenges")
                    )
                    or 0
                )
                == 0
            )
            with pytest.raises(DBAPIError):
                await connection.execute(
                    text(
                        "INSERT INTO platform_credentials "
                        "(id, user_id, credential_id, public_key, device_type, name) "
                        "VALUES (:id, :user, :credential, 'forged', 'single_device', 'forged')"
                    ),
                    {"id": uuid4(), "user": teacher_id, "credential": os.urandom(32)},
                )
            await transaction.rollback()

        async with runtime.begin() as connection:
            await connection.execute(
                text("SELECT set_config('app.platform_operator_id', :id, true)"),
                {"id": str(admin_id)},
            )
            visible_operators = set(
                (await connection.execute(text("SELECT user_id FROM platform_operators"))).scalars()
            )
            assert visible_operators == {admin_id}
            visible_credentials = set(
                (
                    await connection.execute(
                        text("SELECT id FROM platform_credentials " "WHERE id IN (:own, :foreign)"),
                        {"own": own_credential, "foreign": foreign_credential},
                    )
                ).scalars()
            )
            assert visible_credentials == {own_credential}
            visible_challenges = set(
                (
                    await connection.execute(
                        text(
                            "SELECT id FROM platform_webauthn_challenges "
                            "WHERE id IN (:own, :foreign)"
                        ),
                        {"own": own_challenge, "foreign": foreign_challenge},
                    )
                ).scalars()
            )
            assert visible_challenges == {own_challenge}
    finally:
        async with owner.begin() as connection:
            if admin_id is not None:
                await connection.execute(
                    text("DELETE FROM platform_webauthn_challenges WHERE user_id = :id"),
                    {"id": admin_id},
                )
                await connection.execute(
                    text("DELETE FROM platform_mfa_factors WHERE user_id = :id"), {"id": admin_id}
                )
                await connection.execute(
                    text("DELETE FROM platform_credentials WHERE user_id = :id"), {"id": admin_id}
                )
                await connection.execute(
                    text(
                        "UPDATE platform_operators SET bootstrap_allowed = true, "
                        "bootstrap_completed_at = NULL WHERE user_id = :id"
                    ),
                    {"id": admin_id},
                )
            await connection.execute(
                text(
                    "DELETE FROM platform_user_controls WHERE user_id IN "
                    "(SELECT id FROM users WHERE email IN "
                    "('teacher@demo.vepna.local', 'student@demo.vepna.local', "
                    "'student2@demo.vepna.local'))"
                )
            )
            await connection.execute(
                text(
                    "UPDATE users SET must_change_password = false "
                    "WHERE email LIKE '%@demo.vepna.local'"
                )
            )
            await connection.execute(
                text("DELETE FROM organizations WHERE id = :id"), {"id": foreign_org}
            )
            await connection.execute(
                text("DELETE FROM platform_audit_events WHERE actor_user_id = :id"),
                {"id": foreign_operator},
            )
            await connection.execute(
                text("DELETE FROM platform_operators WHERE user_id = :id"),
                {"id": foreign_operator},
            )
            await connection.execute(
                text("DELETE FROM users WHERE id = :id"), {"id": foreign_operator}
            )
        await runtime.dispose()
        await owner.dispose()
        await db.dispose_engine()
        db.get_engine.cache_clear()
        db._get_sessionmaker.cache_clear()
        get_settings.cache_clear()
