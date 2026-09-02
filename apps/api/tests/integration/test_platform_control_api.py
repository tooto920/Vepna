"""Live platform authorization, account enforcement, transactions and RLS."""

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
from vepna.config import Settings, get_settings

pytestmark = pytest.mark.integration


def _csrf(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("vepna_csrf")
    assert token
    return {"Origin": "http://localhost:3000", "X-CSRF-Token": token}


def _login(client: TestClient, email: str, password: str) -> dict[str, object]:
    response = client.post(
        "/auth/login",
        headers={"Origin": "http://localhost:3000"},
        json={"email": email, "password": password, "organization_slug": "vepna-demo"},
    )
    assert response.status_code == 200, response.text
    return response.json()


@contextmanager
def _cookie_session(client: TestClient, cookies: dict[str, str]) -> Iterator[TestClient]:
    """Switch browser identity without starting a second application lifespan."""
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
async def test_real_platform_control_and_database_rls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    migration_url = os.environ.get("MIGRATE_DATABASE_URL")
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    password = os.environ.get("VEPNA_DEV_SEED_PASSWORD")
    if not runtime_url or not migration_url or not redis_url or not password:
        pytest.skip("Live PostgreSQL, Redis, migrations and seed password are required")

    monkeypatch.setenv("VEPNA_ENVIRONMENT", "test")
    monkeypatch.setenv("VEPNA_DATABASE_URL", runtime_url)
    monkeypatch.setenv("VEPNA_REDIS_URL", redis_url)
    monkeypatch.setenv("VEPNA_DEV_SEED_PASSWORD", password)
    monkeypatch.setenv("VEPNA_MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())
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
    settings = Settings(environment="test", database_url=runtime_url, redis_url=redis_url)
    app = create_app(settings)
    suffix = uuid4().hex[:10]
    foreign_org = uuid4()
    foreign_user = uuid4()
    admin_id: UUID | None = None
    owner = create_async_engine(migration_url, pool_pre_ping=True)
    runtime = create_async_engine(runtime_url, pool_pre_ping=True)

    try:
        async with owner.begin() as connection:
            await connection.execute(
                text("INSERT INTO organizations (id, name, slug) VALUES (:id, 'Foreign', :slug)"),
                {"id": foreign_org, "slug": f"platform-foreign-{suffix}"},
            )
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, display_name) "
                    "VALUES (:id, :email, 'not-a-login-hash', 'Foreign User')"
                ),
                {"id": foreign_user, "email": f"platform-foreign-{suffix}@example.test"},
            )
            await connection.execute(
                text(
                    "INSERT INTO memberships (organization_id, user_id, role, activated_at) "
                    "VALUES (:org, :user, 'STUDENT', now())"
                ),
                {"org": foreign_org, "user": foreign_user},
            )

        with TestClient(app) as client:
            teacher_actor = _login(client, "teacher@demo.vepna.local", password)
            teacher_id = UUID(str(teacher_actor["user_id"]))
            assert client.get("/platform/access").status_code == 403
            assert client.get("/platform/users").status_code == 403
            forged = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "REVOKE_SESSIONS",
                            "target_user_id": str(teacher_id),
                            "role": "PLATFORM_ADMIN",
                        }
                    ]
                },
            )
            assert forged.status_code == 403

            client.cookies.clear()
            _login(client, "student@demo.vepna.local", password)
            assert client.get("/platform/access").status_code == 403

            client.cookies.clear()
            _login(client, "teacher@demo.vepna.local", password)
            teacher_session_cookies = dict(client.cookies)

            client.cookies.clear()
            admin_actor = _login(client, "admin@demo.vepna.local", password)
            admin_id = UUID(str(admin_actor["user_id"]))
            access = client.get("/platform/access")
            assert access.status_code == 200
            assert access.json()["mfa_status"] == "DISABLED"
            users = client.get("/platform/users", params={"limit": 50})
            assert users.status_code == 200, users.text
            by_email = {item["email"]: item for item in users.json()["items"]}
            teacher_user_id = by_email["teacher@demo.vepna.local"]["id"]
            student_user_id = by_email["student@demo.vepna.local"]["id"]
            student2_user_id = by_email["student2@demo.vepna.local"]["id"]
            assert any(item["id"] == str(foreign_user) for item in users.json()["items"])

            missing_csrf = client.post("/platform/elevate", json={"current_password": password})
            assert missing_csrf.status_code == 403
            wrong_origin = client.post(
                "/platform/elevate",
                headers={
                    "Origin": "https://attacker.invalid",
                    "X-CSRF-Token": client.cookies.get("vepna_csrf") or "",
                },
                json={"current_password": password},
            )
            assert wrong_origin.status_code == 403
            wrong_password = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": "definitely-wrong-password"},
            )
            assert wrong_password.status_code == 401

            high_risk_denied = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "BLOCK_USER",
                            "target_user_id": student2_user_id,
                            "reason": "Security investigation",
                        }
                    ]
                },
            )
            assert high_risk_denied.status_code == 403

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
            oversized = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {"action": "REVOKE_SESSIONS", "target_user_id": str(uuid4())}
                        for _ in range(26)
                    ]
                },
            )
            assert oversized.status_code == 422

            suspended = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "SUSPEND_USER",
                            "target_user_id": teacher_user_id,
                            "reason": "Temporary account review",
                        }
                    ]
                },
            )
            assert suspended.status_code == 200, suspended.text
            with _cookie_session(client, teacher_session_cookies) as teacher_session:
                assert teacher_session.get("/auth/me").status_code == 401
            with _cookie_session(client, {}) as blocked_login:
                response = blocked_login.post(
                    "/auth/login",
                    headers={"Origin": "http://localhost:3000"},
                    json={
                        "email": "teacher@demo.vepna.local",
                        "password": password,
                        "organization_slug": "vepna-demo",
                    },
                )
                assert response.status_code == 401

            elevated_for_reactivation = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": password},
            )
            assert elevated_for_reactivation.status_code == 200
            reactivated = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "REACTIVATE_USER",
                            "target_user_id": teacher_user_id,
                            "reason": "Account review completed",
                        }
                    ]
                },
            )
            assert reactivated.status_code == 200

            with _cookie_session(client, {}) as student_session:
                _login(student_session, "student@demo.vepna.local", password)
                student_session_cookies = dict(student_session.cookies)
            rolled_back = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "SUSPEND_USER",
                            "target_user_id": student_user_id,
                            "reason": "Must roll back",
                        },
                        {
                            "action": "REVOKE_SESSIONS",
                            "target_user_id": str(uuid4()),
                        },
                    ]
                },
            )
            assert rolled_back.status_code == 404
            with _cookie_session(client, student_session_cookies) as student_session:
                assert student_session.get("/auth/me").status_code == 200

            elevated = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": password},
            )
            assert elevated.status_code == 200
            assert elevated.json()["elevated"] is True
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

            blocked = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "BLOCK_USER",
                            "target_user_id": student2_user_id,
                            "reason": "Verified security restriction",
                        }
                    ]
                },
            )
            assert blocked.status_code == 200
            assert client.get("/platform/security").json()["restricted_accounts"]["BLOCKED"] >= 1
            assert (
                client.post(
                    "/platform/actions/apply",
                    headers=_csrf(client),
                    json={
                        "actions": [
                            {
                                "action": "REACTIVATE_USER",
                                "target_user_id": student2_user_id,
                                "reason": "Security restriction cleared",
                            }
                        ]
                    },
                ).status_code
                == 200
            )
            forced_reset = client.post(
                "/platform/actions/apply",
                headers=_csrf(client),
                json={
                    "actions": [
                        {
                            "action": "REQUIRE_PASSWORD_RESET",
                            "target_user_id": student2_user_id,
                            "reason": "Verified account recovery requirement",
                        }
                    ]
                },
            )
            assert forced_reset.status_code == 200, forced_reset.text
            with _cookie_session(client, {}) as reset_required_login:
                denied_login = reset_required_login.post(
                    "/auth/login",
                    headers={"Origin": "http://localhost:3000"},
                    json={
                        "email": "student2@demo.vepna.local",
                        "password": password,
                        "organization_slug": "vepna-demo",
                    },
                )
                assert denied_login.status_code == 403
                assert "vepna_session" not in reset_required_login.cookies
            audit = client.get("/platform/audit")
            assert audit.status_code == 200
            assert any(item["action"] == "platform.action.block_user" for item in audit.json())
            assert any(
                item["action"] == "platform.action.require_password_reset" for item in audit.json()
            )

            enrollment = client.post("/platform/mfa/enrollment", headers=_csrf(client))
            assert enrollment.status_code == 200, enrollment.text
            secret = enrollment.json()["secret"]
            invalid_totp = client.post(
                "/platform/mfa/enrollment/verify",
                headers=_csrf(client),
                json={"totp_code": "000000"},
            )
            assert invalid_totp.status_code == 401
            totp_code = pyotp.TOTP(secret).now()
            verified = client.post(
                "/platform/mfa/enrollment/verify",
                headers=_csrf(client),
                json={"totp_code": totp_code},
            )
            assert verified.status_code == 200, verified.text
            recovery_code = verified.json()["recovery_codes"][0]
            assert client.get("/platform/access").json()["elevated"] is False
            replayed_totp = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": password, "totp_code": totp_code},
            )
            assert replayed_totp.status_code == 401
            recovery_elevation = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": password, "recovery_code": recovery_code},
            )
            assert recovery_elevation.status_code == 200
            reused_recovery = client.post(
                "/platform/elevate",
                headers=_csrf(client),
                json={"current_password": password, "recovery_code": recovery_code},
            )
            assert reused_recovery.status_code == 401
            audit_payload = client.get("/platform/audit").text
            assert secret not in audit_payload
            assert recovery_code not in audit_payload

        # Database-level adversarial proof: a forged GUC with a normal teacher
        # ID cannot open global platform RLS, while the independently granted
        # operator can inspect tenant memberships without disabling RLS.
        async with runtime.connect() as connection:
            transaction = await connection.begin()
            await connection.execute(
                text("SELECT set_config('app.platform_operator_id', :id, true)"),
                {"id": str(teacher_id)},
            )
            assert (
                int(
                    await connection.scalar(text("SELECT count(*) FROM platform_user_controls"))
                    or 0
                )
                == 0
            )
            assert int(await connection.scalar(text("SELECT count(*) FROM memberships")) or 0) == 0
            with pytest.raises(DBAPIError):
                await connection.execute(
                    text(
                        "INSERT INTO platform_user_controls "
                        "(user_id, state, reason, updated_by_user_id) "
                        "VALUES (:target, 'BLOCKED', 'forged', :actor)"
                    ),
                    {"target": foreign_user, "actor": teacher_id},
                )
            await transaction.rollback()

        async with runtime.begin() as connection:
            await connection.execute(
                text("SELECT set_config('app.platform_operator_id', :id, true)"),
                {"id": str(admin_id)},
            )
            membership_count = int(
                await connection.scalar(text("SELECT count(*) FROM memberships")) or 0
            )
            assert membership_count >= 6
            assert bool(
                await connection.scalar(
                    text("SELECT vepna_is_platform_operator(:id)"), {"id": admin_id}
                )
            )
    finally:
        async with owner.begin() as connection:
            if admin_id is not None:
                await connection.execute(
                    text("DELETE FROM platform_mfa_factors WHERE user_id = :id"),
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
                    "WHERE email = 'student2@demo.vepna.local'"
                )
            )
            await connection.execute(
                text("DELETE FROM organizations WHERE id = :id"), {"id": foreign_org}
            )
            await connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": foreign_user})
        await runtime.dispose()
        await owner.dispose()
        await db.dispose_engine()
        db.get_engine.cache_clear()
        db._get_sessionmaker.cache_clear()
        get_settings.cache_clear()
