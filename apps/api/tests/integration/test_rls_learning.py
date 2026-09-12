"""Live PostgreSQL verification for identity and learning-domain RLS.

Run against a fully migrated database. ``VEPNA_TEST_DATABASE_URL`` must use
the non-owner ``vepna_app`` role; ``MIGRATE_DATABASE_URL`` must be able to
provision and clean isolated test tenants.
"""

import os
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

pytestmark = pytest.mark.integration

TENANT_TABLES = (
    "memberships",
    "sessions",
    "audit_logs",
    "member_activation_tokens",
    "password_reset_tokens",
    "school_classes",
    "class_memberships",
    "teacher_class_assignments",
    "courses",
    "lessons",
    "assignments",
    "submissions",
    "ai_conversations",
    "ai_messages",
    "ai_usage",
)


def _ids() -> dict[str, UUID]:
    return {
        name: uuid4()
        for name in (
            "org",
            "admin",
            "student",
            "class",
            "course",
            "lesson",
            "assignment",
            "submission",
            "ai_conversation",
            "ai_message",
            "ai_usage",
            "session",
            "audit",
            "admin_notification",
            "student_notification",
            "activation",
            "password_reset",
        )
    }


async def _seed_tenant(connection: AsyncConnection, ids: dict[str, UUID], label: str) -> None:
    await connection.execute(
        text("INSERT INTO organizations (id, name, slug) VALUES (:id, :name, :slug)"),
        {
            "id": ids["org"],
            "name": f"School {label}",
            "slug": f"rls-{label.lower()}-{ids['org'].hex[:8]}",
        },
    )
    await connection.execute(
        text(
            "INSERT INTO users (id, email, password_hash, display_name) VALUES "
            "(:admin, :admin_email, 'not-a-login-hash', :admin_name), "
            "(:student, :student_email, 'not-a-login-hash', :student_name)"
        ),
        {
            "admin": ids["admin"],
            "admin_email": f"admin-{ids['org'].hex[:8]}@example.test",
            "admin_name": f"Admin {label}",
            "student": ids["student"],
            "student_email": f"student-{ids['org'].hex[:8]}@example.test",
            "student_name": f"Student {label}",
        },
    )
    await connection.execute(
        text("SELECT set_config('app.org_id', :org_id, true)"),
        {"org_id": str(ids["org"])},
    )
    await connection.execute(
        text(
            "INSERT INTO memberships (organization_id, user_id, role) VALUES "
            "(:org, :admin, 'SCHOOL_ADMIN'), (:org, :student, 'STUDENT')"
        ),
        ids,
    )
    await connection.execute(
        text(
            "INSERT INTO member_activation_tokens "
            "(id, organization_id, user_id, token_hash, expires_at, created_by_user_id) "
            "VALUES (:activation, :org, :student, :token_hash, "
            "now() + interval '1 hour', :admin)"
        ),
        {**ids, "token_hash": ids["activation"].bytes + ids["activation"].bytes},
    )
    await connection.execute(
        text(
            "INSERT INTO password_reset_tokens "
            "(id, organization_id, user_id, token_hash, expires_at) "
            "VALUES (:password_reset, :org, :student, :token_hash, "
            "now() + interval '30 minutes')"
        ),
        {
            **ids,
            "token_hash": ids["password_reset"].bytes + ids["password_reset"].bytes,
        },
    )
    await connection.execute(
        text(
            "INSERT INTO school_classes "
            "(id, organization_id, name, academic_year, created_by_user_id) "
            "VALUES (:class, :org, :name, '2026/2027', :admin)"
        ),
        {**ids, "name": f"Class {label}"},
    )
    await connection.execute(
        text(
            "INSERT INTO class_memberships "
            "(organization_id, class_id, student_user_id) "
            "VALUES (:org, :class, :student)"
        ),
        ids,
    )
    await connection.execute(
        text(
            "INSERT INTO teacher_class_assignments "
            "(organization_id, class_id, teacher_user_id) VALUES (:org, :class, :admin)"
        ),
        ids,
    )
    await connection.execute(
        text(
            "INSERT INTO courses (id, organization_id, title, created_by_user_id) "
            "VALUES (:course, :org, :title, :admin)"
        ),
        {**ids, "title": f"Course {label}"},
    )
    await connection.execute(
        text(
            "INSERT INTO lessons (id, organization_id, course_id, position, title) "
            "VALUES (:lesson, :org, :course, 1, :title)"
        ),
        {**ids, "title": f"Lesson {label}"},
    )
    await connection.execute(
        text(
            "INSERT INTO assignments "
            "(id, organization_id, class_id, lesson_id, title, status, "
            "created_by_user_id, published_at) VALUES "
            "(:assignment, :org, :class, :lesson, :title, 'PUBLISHED', :admin, now())"
        ),
        {**ids, "title": f"Assignment {label}"},
    )
    await connection.execute(
        text(
            "INSERT INTO submissions "
            "(id, organization_id, assignment_id, student_user_id, attempt_no, code) "
            "VALUES (:submission, :org, :assignment, :student, 1, 'print(1)')"
        ),
        ids,
    )
    await connection.execute(
        text(
            "INSERT INTO ai_conversations "
            "(id, organization_id, owner_user_id, assignment_id, title) "
            "VALUES (:ai_conversation, :org, :student, :assignment, :title)"
        ),
        {**ids, "title": f"Tutor {label}"},
    )
    await connection.execute(
        text(
            "INSERT INTO ai_messages "
            "(id, organization_id, conversation_id, role, content) "
            "VALUES (:ai_message, :org, :ai_conversation, 'USER', 'Pomoz mi s úlohou')"
        ),
        ids,
    )
    await connection.execute(
        text(
            "INSERT INTO ai_usage "
            "(id, organization_id, user_id, conversation_id, provider, model, success) "
            "VALUES (:ai_usage, :org, :student, :ai_conversation, 'test', 'test-model', true)"
        ),
        ids,
    )
    await connection.execute(
        text(
            "INSERT INTO sessions "
            "(id, organization_id, user_id, token_hash, csrf_token_hash, expires_at) "
            "VALUES (:session, :org, :admin, :token_hash, :csrf_hash, "
            "now() + interval '1 hour')"
        ),
        {
            **ids,
            "token_hash": ids["session"].bytes + ids["session"].bytes,
            "csrf_hash": ids["audit"].bytes + ids["audit"].bytes,
        },
    )
    await connection.execute(
        text(
            "INSERT INTO audit_logs "
            "(id, organization_id, actor_user_id, action, resource_type) "
            "VALUES (:audit, :org, :admin, 'test', 'rls')"
        ),
        ids,
    )
    await connection.execute(
        text(
            "INSERT INTO notifications "
            "(id, organization_id, recipient_membership_id, type, title, body, dedupe_key) "
            "VALUES "
            "(:admin_notification, :org, :admin, 'SUBMISSION_CREATED', "
            "'New submission', 'A student submitted work.', 'admin-test'), "
            "(:student_notification, :org, :student, 'ASSIGNMENT_PUBLISHED', "
            "'New assignment', 'An assignment was published.', 'student-test')"
        ),
        ids,
    )


@pytest.mark.asyncio
async def test_tenant_tables_fail_closed_without_matching_context() -> None:
    database_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("VEPNA_TEST_DATABASE_URL is not configured")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            await connection.execute(
                text("SELECT set_config('app.org_id', :org_id, true)"),
                {"org_id": str(uuid4())},
            )
            for table in TENANT_TABLES:
                count = await connection.scalar(text(f"SELECT count(*) FROM {table}"))
                assert count == 0, f"RLS leaked rows from {table}"
            notification_count = await connection.scalar(text("SELECT count(*) FROM notifications"))
            assert notification_count == 0, "notifications leaked without membership context"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_runtime_role_isolates_every_tenant_object_and_mutation() -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    migration_url = os.environ.get("MIGRATE_DATABASE_URL")
    if not runtime_url or not migration_url:
        pytest.skip("VEPNA_TEST_DATABASE_URL and MIGRATE_DATABASE_URL are required")

    tenant_a, tenant_b = _ids(), _ids()
    migration_engine = create_async_engine(migration_url, pool_pre_ping=True)
    runtime_engine = create_async_engine(runtime_url, pool_pre_ping=True)
    try:
        async with migration_engine.begin() as connection:
            await _seed_tenant(connection, tenant_a, "A")
            await _seed_tenant(connection, tenant_b, "B")

        async with runtime_engine.connect() as connection:
            await connection.execute(
                text("SELECT set_config('app.org_id', :org_id, true)"),
                {"org_id": str(tenant_a["org"])},
            )
            for table in TENANT_TABLES:
                visible_orgs = set(
                    (
                        await connection.execute(text(f"SELECT organization_id FROM {table}"))
                    ).scalars()
                )
                assert visible_orgs == {tenant_a["org"]}, f"{table} leaked tenant B"

            await connection.execute(
                text("SELECT set_config('app.membership_id', :membership_id, true)"),
                {"membership_id": str(tenant_a["student"])},
            )
            visible_notifications = set(
                (await connection.execute(text("SELECT id FROM notifications"))).scalars()
            )
            assert visible_notifications == {tenant_a["student_notification"]}
            assert (
                await connection.scalar(
                    text("SELECT id FROM notifications WHERE id = :id"),
                    {"id": tenant_a["admin_notification"]},
                )
                is None
            )
            assert (
                await connection.scalar(
                    text("SELECT id FROM notifications WHERE id = :id"),
                    {"id": tenant_b["student_notification"]},
                )
                is None
            )
            denied_update = await connection.execute(
                text("UPDATE notifications SET read_at = now() WHERE id = :id"),
                {"id": tenant_a["admin_notification"]},
            )
            assert denied_update.rowcount == 0
            own_update = await connection.execute(
                text("UPDATE notifications SET read_at = now() WHERE id = :id"),
                {"id": tenant_a["student_notification"]},
            )
            assert own_update.rowcount == 1

            notification_savepoint = await connection.begin_nested()
            with pytest.raises(DBAPIError):
                await connection.execute(
                    text(
                        "INSERT INTO notifications "
                        "(id, organization_id, recipient_membership_id, type, title, body, "
                        "dedupe_key) VALUES (:id, :org, :recipient, 'ASSIGNMENT_PUBLISHED', "
                        "'forged', 'cross-tenant', 'forged-cross-tenant')"
                    ),
                    {
                        "id": uuid4(),
                        "org": tenant_b["org"],
                        "recipient": tenant_b["student"],
                    },
                )
            await notification_savepoint.rollback()

            guessed = await connection.scalar(
                text("SELECT id FROM courses WHERE id = :id"),
                {"id": tenant_b["course"]},
            )
            assert guessed is None
            guessed_conversation = await connection.scalar(
                text("SELECT id FROM ai_conversations WHERE id = :id"),
                {"id": tenant_b["ai_conversation"]},
            )
            assert guessed_conversation is None
            update = await connection.execute(
                text("UPDATE courses SET title = 'tampered' WHERE id = :id"),
                {"id": tenant_b["course"]},
            )
            assert update.rowcount == 0

            savepoint = await connection.begin_nested()
            with pytest.raises(DBAPIError):
                await connection.execute(
                    text(
                        "INSERT INTO courses "
                        "(id, organization_id, title, created_by_user_id) "
                        "VALUES (:id, :org, 'forged', :admin)"
                    ),
                    {
                        "id": uuid4(),
                        "org": tenant_b["org"],
                        "admin": tenant_b["admin"],
                    },
                )
            await savepoint.rollback()

            await connection.execute(
                text("SELECT set_config('app.org_id', :org_id, true)"),
                {"org_id": str(tenant_b["org"])},
            )
            for table in TENANT_TABLES:
                visible_orgs = set(
                    (
                        await connection.execute(text(f"SELECT organization_id FROM {table}"))
                    ).scalars()
                )
                assert visible_orgs == {tenant_b["org"]}, f"{table} leaked tenant A"
            await connection.execute(
                text("SELECT set_config('app.membership_id', :membership_id, true)"),
                {"membership_id": str(tenant_b["student"])},
            )
            tenant_b_notifications = set(
                (await connection.execute(text("SELECT id FROM notifications"))).scalars()
            )
            assert tenant_b_notifications == {tenant_b["student_notification"]}
    finally:
        async with migration_engine.begin() as connection:
            for table in (
                "notifications",
                "password_reset_tokens",
                "member_activation_tokens",
                "ai_usage",
                "ai_messages",
                "ai_conversations",
                "submissions",
                "assignments",
                "lessons",
                "teacher_class_assignments",
                "class_memberships",
                "courses",
                "school_classes",
                "audit_logs",
                "sessions",
                "memberships",
            ):
                await connection.execute(
                    text(f"DELETE FROM {table} WHERE organization_id IN (:a, :b)"),
                    {"a": tenant_a["org"], "b": tenant_b["org"]},
                )
            await connection.execute(
                text("DELETE FROM organizations WHERE id IN (:a, :b)"),
                {"a": tenant_a["org"], "b": tenant_b["org"]},
            )
            await connection.execute(
                text("DELETE FROM users WHERE id IN (:a1, :a2, :b1, :b2)"),
                {
                    "a1": tenant_a["admin"],
                    "a2": tenant_a["student"],
                    "b1": tenant_b["admin"],
                    "b2": tenant_b["student"],
                },
            )
        await runtime_engine.dispose()
        await migration_engine.dispose()
