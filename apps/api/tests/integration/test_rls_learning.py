"""Live PostgreSQL checks for the learning-domain RLS policies.

Run with ``VEPNA_TEST_DATABASE_URL=postgresql+psycopg://...`` against a
migrated database using the non-owner ``vepna_app`` role. The test is skipped
by default so local unit workflows do not require Docker.
"""

import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_learning_tables_fail_closed_without_matching_tenant_context() -> None:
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
            for table in (
                "school_classes",
                "class_memberships",
                "teacher_class_assignments",
                "courses",
                "lessons",
                "assignments",
                "submissions",
            ):
                count = await connection.scalar(text(f"SELECT count(*) FROM {table}"))
                assert count == 0, f"RLS leaked rows from {table}"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_runtime_role_cannot_read_another_organization() -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    migration_url = os.environ.get("MIGRATE_DATABASE_URL")
    if not runtime_url or not migration_url:
        pytest.skip("VEPNA_TEST_DATABASE_URL and MIGRATE_DATABASE_URL are required")

    org_a, org_b = uuid4(), uuid4()
    admin_a, admin_b = uuid4(), uuid4()
    class_a, class_b = uuid4(), uuid4()
    migration_engine = create_async_engine(migration_url, pool_pre_ping=True)
    runtime_engine = create_async_engine(runtime_url, pool_pre_ping=True)
    try:
        async with migration_engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO organizations (id, name, slug) VALUES "
                    "(:id, :name, :slug), (:id2, :name2, :slug2)"
                ),
                {
                    "id": org_a,
                    "name": "School A",
                    "slug": f"rls-a-{org_a.hex[:8]}",
                    "id2": org_b,
                    "name2": "School B",
                    "slug2": f"rls-b-{org_b.hex[:8]}",
                },
            )
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, display_name) VALUES "
                    "(:id, :email, 'not-a-login-hash', 'Admin A'), "
                    "(:id2, :email2, 'not-a-login-hash', 'Admin B')"
                ),
                {
                    "id": admin_a,
                    "email": f"admin-a-{org_a.hex[:8]}@example.test",
                    "id2": admin_b,
                    "email2": f"admin-b-{org_b.hex[:8]}@example.test",
                },
            )
            for organization_id, admin_id, class_id, name in (
                (org_a, admin_a, class_a, "A class"),
                (org_b, admin_b, class_b, "B class"),
            ):
                await connection.execute(
                    text("SELECT set_config('app.org_id', :org_id, true)"),
                    {"org_id": str(organization_id)},
                )
                await connection.execute(
                    text(
                        "INSERT INTO memberships (organization_id, user_id, role) "
                        "VALUES (:organization_id, :user_id, 'SCHOOL_ADMIN')"
                    ),
                    {"organization_id": organization_id, "user_id": admin_id},
                )
                await connection.execute(
                    text(
                        "INSERT INTO school_classes "
                        "(id, organization_id, name, academic_year, created_by_user_id) "
                        "VALUES (:id, :organization_id, :name, '2026/2027', :created_by_user_id)"
                    ),
                    {
                        "id": class_id,
                        "organization_id": organization_id,
                        "name": name,
                        "created_by_user_id": admin_id,
                    },
                )

        async with runtime_engine.connect() as connection:
            await connection.execute(
                text("SELECT set_config('app.org_id', :org_id, true)"),
                {"org_id": str(org_a)},
            )
            visible = set(
                (await connection.execute(text("SELECT id FROM school_classes"))).scalars()
            )
            assert visible == {class_a}
            await connection.execute(
                text("SELECT set_config('app.org_id', :org_id, true)"),
                {"org_id": str(org_b)},
            )
            visible = set(
                (await connection.execute(text("SELECT id FROM school_classes"))).scalars()
            )
            assert visible == {class_b}
    finally:
        async with migration_engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM organizations WHERE id IN (:id, :id2)"),
                {"id": org_a, "id2": org_b},
            )
        await runtime_engine.dispose()
        await migration_engine.dispose()
