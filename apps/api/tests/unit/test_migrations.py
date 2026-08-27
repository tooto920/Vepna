from pathlib import Path


def test_learning_migration_contains_rls_for_every_tenant_table() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0002_learning_domain.py"
    source = migration.read_text(encoding="utf-8")
    for table in (
        "school_classes",
        "class_memberships",
        "teacher_class_assignments",
        "courses",
        "lessons",
        "assignments",
        "submissions",
    ):
        assert f'"{table}"' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "NULLIF(current_setting('app.org_id', true), '')" in source


def test_identity_migration_grants_only_session_runtime_capabilities() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0001_identity_tenancy.py"
    source = migration.read_text(encoding="utf-8")
    assert "GRANT SELECT ON organizations, users, memberships TO vepna_app" in source
    assert "GRANT SELECT, INSERT, UPDATE ON sessions TO vepna_app" in source
    assert "REVOKE UPDATE, DELETE ON audit_logs FROM vepna_app" in source
