"""Live admin lifecycle through FastAPI, PostgreSQL RLS, Redis and real sessions."""

import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import text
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


@pytest.mark.asyncio
async def test_real_admin_member_lifecycle(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    migration_url = os.environ.get("MIGRATE_DATABASE_URL")
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    demo_password = os.environ.get("VEPNA_DEV_SEED_PASSWORD")
    if not runtime_url or not migration_url or not redis_url or not demo_password:
        pytest.skip("Live PostgreSQL, Redis and the development seed password are required")

    monkeypatch.setenv("VEPNA_ENVIRONMENT", "test")
    monkeypatch.setenv("VEPNA_DATABASE_URL", runtime_url)
    monkeypatch.setenv("VEPNA_REDIS_URL", redis_url)
    monkeypatch.setenv("VEPNA_EMAIL_DEV_TOKEN_PREVIEW", "true")
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._get_sessionmaker.cache_clear()

    from scripts.seed_dev import seed

    await seed()
    suffix = uuid4().hex[:10]
    email = f"beta-{suffix}@demo.vepna.local"
    first_password = f"Beta-safe-{suffix}-A1!"
    second_password = f"Beta-safe-{suffix}-B2!"
    foreign_org = uuid4()
    foreign_user = uuid4()
    new_user_id: str | None = None
    owner = create_async_engine(migration_url, pool_pre_ping=True)
    redis = Redis.from_url(redis_url, decode_responses=True)
    await redis.delete(
        "vepna:ratelimit:login:ip:testclient",
        "vepna:ratelimit:activation:ip:testclient",
        "vepna:ratelimit:password:ip:testclient",
        rate_limit._account_key("admin@demo.vepna.local"),
        rate_limit._account_key("student@demo.vepna.local"),
        rate_limit._account_key("teacher@demo.vepna.local"),
        rate_limit._account_key(email),
    )
    try:
        async with owner.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO organizations (id, name, slug) "
                    "VALUES (:id, 'Foreign school', :slug)"
                ),
                {"id": foreign_org, "slug": f"foreign-{suffix}"},
            )
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, display_name) "
                    "VALUES (:id, :email, 'unused', 'Foreign member')"
                ),
                {"id": foreign_user, "email": f"foreign-{suffix}@example.test"},
            )
            await connection.execute(
                text(
                    "INSERT INTO memberships "
                    "(organization_id, user_id, role, activated_at) "
                    "VALUES (:org, :user, 'STUDENT', now())"
                ),
                {"org": foreign_org, "user": foreign_user},
            )

        app = create_app(
            Settings(
                environment="test",
                database_url=runtime_url,
                redis_url=redis_url,
            )
        )
        with TestClient(app) as student:
            _login(student, "student@demo.vepna.local", demo_password)
            assert student.get("/admin/members").status_code == 403
        with TestClient(app) as teacher:
            _login(teacher, "teacher@demo.vepna.local", demo_password)
            assert teacher.get("/admin/members").status_code == 403

        with TestClient(app) as admin:
            _login(admin, "admin@demo.vepna.local", demo_password)
            school_class = next(
                item for item in admin.get("/classes").json() if item["name"] == "1.A"
            )
            filtered = admin.get(
                "/admin/members",
                params={"q": "Eli", "role": "STUDENT", "status": "ACTIVE", "limit": 30},
            )
            assert filtered.status_code == 200, filtered.text
            assert filtered.json()["total"] >= 1
            assert all(item["role"] == "STUDENT" for item in filtered.json()["items"])
            assert admin.get("/admin/members", params={"limit": 201}).status_code == 422
            assert admin.get(f"/admin/members/{foreign_user}").status_code == 404

            missing_csrf = admin.post(
                "/admin/members",
                headers={"Origin": "http://localhost:3000"},
                json={"email": email, "display_name": "Beta Student", "role": "STUDENT"},
            )
            assert missing_csrf.status_code == 403
            forged = admin.post(
                "/admin/members",
                headers=_csrf(admin),
                json={
                    "email": email,
                    "display_name": "Beta Student",
                    "role": "STUDENT",
                    "organization_id": str(foreign_org),
                },
            )
            assert forged.status_code == 422
            provisioned = admin.post(
                "/admin/members",
                headers=_csrf(admin),
                json={"email": email, "display_name": "Beta Student", "role": "STUDENT"},
            )
            assert provisioned.status_code == 201, provisioned.text
            body = provisioned.json()
            assert "password" not in body
            assert body["member"]["status"] == "INVITATION_SENT"
            assert body["activation_token"]
            activation_token = body["activation_token"]
            new_user_id = body["member"]["user_id"]

        with TestClient(app) as malformed_client:
            malformed = malformed_client.post(
                "/auth/activate",
                headers={"Origin": "http://localhost:3000"},
                json={
                    "organization_slug": "vepna-demo",
                    "token": "not-a-valid-opaque-token",
                    "password": first_password,
                },
            )
            assert malformed.status_code == 422

        async with owner.begin() as connection:
            await connection.execute(
                text(
                    "UPDATE member_activation_tokens "
                    "SET expires_at = now() - interval '1 minute' "
                    "WHERE user_id = :user_id AND used_at IS NULL"
                ),
                {"user_id": new_user_id},
            )
        with TestClient(app) as expired_client:
            expired = expired_client.post(
                "/auth/activate",
                headers={"Origin": "http://localhost:3000"},
                json={
                    "organization_slug": "vepna-demo",
                    "token": activation_token,
                    "password": first_password,
                },
            )
            assert expired.status_code == 400

        with TestClient(app) as admin:
            _login(admin, "admin@demo.vepna.local", demo_password)
            reissued = admin.post(f"/admin/members/{new_user_id}/activation", headers=_csrf(admin))
            assert reissued.status_code == 200
            activation_token = reissued.json()["activation_token"]

        with TestClient(app) as activation_client:
            activated = activation_client.post(
                "/auth/activate",
                headers={"Origin": "http://localhost:3000"},
                json={
                    "organization_slug": "vepna-demo",
                    "token": activation_token,
                    "password": first_password,
                },
            )
            assert activated.status_code == 204, activated.text
            reused = activation_client.post(
                "/auth/activate",
                headers={"Origin": "http://localhost:3000"},
                json={
                    "organization_slug": "vepna-demo",
                    "token": activation_token,
                    "password": first_password,
                },
            )
            assert reused.status_code == 400

        with TestClient(app) as member_session:
            actor = _login(member_session, email, first_password)
            assert actor["role"] == "STUDENT"
            first_session_cookies = dict(member_session.cookies)
            member_session.cookies.clear()
            _login(member_session, email, first_password)
            account = member_session.get("/auth/account")
            assert account.status_code == 200
            assert account.json()["email"] == email
            profile = member_session.patch(
                "/auth/account",
                headers=_csrf(member_session),
                json={"display_name": "Beta Člen"},
            )
            assert profile.status_code == 200
            assert len(member_session.get("/auth/sessions").json()) == 2
            wrong_password = member_session.post(
                "/auth/password",
                headers=_csrf(member_session),
                json={"current_password": "wrong-password", "new_password": second_password},
            )
            assert wrong_password.status_code == 401
            changed = member_session.post(
                "/auth/password",
                headers=_csrf(member_session),
                json={"current_password": first_password, "new_password": second_password},
            )
            assert changed.status_code == 200
            assert changed.json()["revoked_count"] == 1
            current_session_cookies = dict(member_session.cookies)
            member_session.cookies.clear()
            for name, value in first_session_cookies.items():
                member_session.cookies.set(name, value)
            assert member_session.get("/auth/me").status_code == 401

        with TestClient(app) as admin:
            _login(admin, "admin@demo.vepna.local", demo_password)
            assigned = admin.post(
                f"/classes/{school_class['id']}/members/bulk",
                headers=_csrf(admin),
                json={"action": "ADD", "role": "STUDENT", "user_ids": [new_user_id]},
            )
            assert assigned.status_code == 200, assigned.text
            detail = admin.get(f"/admin/members/{new_user_id}")
            assert {item["id"] for item in detail.json()["classes"]} == {school_class["id"]}
            duplicate = admin.post(
                f"/classes/{school_class['id']}/members/bulk",
                headers=_csrf(admin),
                json={"action": "ADD", "role": "STUDENT", "user_ids": [new_user_id]},
            )
            assert duplicate.status_code == 409
            cross_tenant_bulk = admin.post(
                f"/classes/{school_class['id']}/members/bulk",
                headers=_csrf(admin),
                json={"action": "ADD", "role": "STUDENT", "user_ids": [str(foreign_user)]},
            )
            assert cross_tenant_bulk.status_code == 404
            invalid_origin = admin.post(
                f"/admin/members/{new_user_id}/deactivate",
                headers={
                    "Origin": "https://attacker.example",
                    "X-CSRF-Token": admin.cookies.get("vepna_csrf") or "",
                },
            )
            assert invalid_origin.status_code == 403
            deactivated = admin.post(
                f"/admin/members/{new_user_id}/deactivate", headers=_csrf(admin)
            )
            assert deactivated.status_code == 200
            assert deactivated.json()["status"] == "DEACTIVATED"
            assert deactivated.json()["classes"] == []
            assert (
                admin.post(
                    f"/admin/members/{new_user_id}/deactivate", headers=_csrf(admin)
                ).status_code
                == 409
            )

        with TestClient(app) as stale_member:
            for name, value in current_session_cookies.items():
                stale_member.cookies.set(name, value)
            assert stale_member.get("/auth/me").status_code == 401
        with TestClient(app) as blocked:
            failed_login = blocked.post(
                "/auth/login",
                headers={"Origin": "http://localhost:3000"},
                json={
                    "email": email,
                    "password": second_password,
                    "organization_slug": "vepna-demo",
                },
            )
            assert failed_login.status_code == 401

        with TestClient(app) as admin:
            _login(admin, "admin@demo.vepna.local", demo_password)
            reactivated = admin.post(
                f"/admin/members/{new_user_id}/reactivate", headers=_csrf(admin)
            )
            assert reactivated.status_code == 200
            assert reactivated.json()["status"] == "ACTIVE"
            assert reactivated.json()["classes"] == []
            assert (
                admin.post(
                    f"/admin/members/{new_user_id}/reactivate", headers=_csrf(admin)
                ).status_code
                == 409
            )
            changed_role = admin.patch(
                f"/admin/members/{new_user_id}/role",
                headers=_csrf(admin),
                json={"role": "TEACHER"},
            )
            assert changed_role.status_code == 200
            assert changed_role.json()["role"] == "TEACHER"
            bulk_down = admin.post(
                "/admin/members/bulk",
                headers=_csrf(admin),
                json={"action": "DEACTIVATE", "user_ids": [new_user_id]},
            )
            assert bulk_down.status_code == 200
            bulk_up = admin.post(
                "/admin/members/bulk",
                headers=_csrf(admin),
                json={"action": "REACTIVATE", "user_ids": [new_user_id]},
            )
            assert bulk_up.status_code == 200
            too_large = admin.post(
                "/admin/members/bulk",
                headers=_csrf(admin),
                json={"action": "DEACTIVATE", "user_ids": [str(uuid4()) for _ in range(51)]},
            )
            assert too_large.status_code == 422
            assert (
                admin.post(
                    f"/admin/members/{foreign_user}/deactivate", headers=_csrf(admin)
                ).status_code
                == 404
            )
            assert admin.get("/admin/audit", params={"limit": 200}).status_code == 200

        with TestClient(app) as teacher_login:
            assert _login(teacher_login, email, second_password)["role"] == "TEACHER"
    finally:
        await redis.delete(
            "vepna:ratelimit:login:ip:testclient",
            "vepna:ratelimit:activation:ip:testclient",
            "vepna:ratelimit:password:ip:testclient",
            rate_limit._account_key(email),
        )
        await redis.aclose()
        async with owner.begin() as connection:
            if new_user_id:
                cleanup_statements = (
                    "DELETE FROM member_activation_tokens WHERE user_id = :user_id",
                    "DELETE FROM teacher_class_assignments WHERE teacher_user_id = :user_id",
                    "DELETE FROM class_memberships WHERE student_user_id = :user_id",
                    "DELETE FROM sessions WHERE user_id = :user_id",
                    "DELETE FROM audit_logs WHERE resource_id = :user_id",
                    "DELETE FROM memberships WHERE user_id = :user_id",
                )
                for statement in cleanup_statements:
                    await connection.execute(text(statement), {"user_id": new_user_id})
                await connection.execute(
                    text("DELETE FROM users WHERE id = :id"), {"id": new_user_id}
                )
            await connection.execute(
                text("DELETE FROM memberships WHERE organization_id = :org"), {"org": foreign_org}
            )
            await connection.execute(
                text("DELETE FROM organizations WHERE id = :org"), {"org": foreign_org}
            )
            await connection.execute(
                text("DELETE FROM users WHERE id = :user"), {"user": foreign_user}
            )
        await owner.dispose()
        await db.dispose_engine()
        db.get_engine.cache_clear()
        db._get_sessionmaker.cache_clear()
        get_settings.cache_clear()
