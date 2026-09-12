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


def test_session_security_migration_revokes_legacy_unbound_sessions() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0003_session_security.py"
    source = migration.read_text(encoding="utf-8")
    assert 'op.add_column("sessions"' in source
    assert "csrf_token_hash" in source
    assert "revoked_at = COALESCE(revoked_at, now())" in source
    assert 'op.alter_column("sessions", "csrf_token_hash", nullable=False)' in source


def test_product_workflow_migration_adds_publication_review_and_session_rls() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0004_product_workflow.py"
    source = migration.read_text(encoding="utf-8")
    assert "ck_assignments_status" in source
    assert "published_at" in source
    assert "reviewed_by_user_id" in source
    assert "fk_submissions_reviewer_membership" in source
    assert "sessions_tenant_isolation" in source
    assert "ALTER TABLE sessions FORCE ROW LEVEL SECURITY" in source
    assert "UPDATE sessions SET revoked_at = COALESCE(revoked_at, now())" in source


def test_development_db_bootstrap_separates_superuser_from_migration_role() -> None:
    repository = Path(__file__).parents[4]
    bootstrap = (repository / "infra" / "postgres" / "init" / "001-roles.sh").read_text(
        encoding="utf-8"
    )
    compose = (repository / "infra" / "compose" / "dev.yml").read_text(encoding="utf-8")

    assert "CREATE ROLE vepna_migrate" in bootstrap
    assert "NOSUPERUSER BYPASSRLS" in bootstrap
    assert 'ALTER DATABASE :"db_name" OWNER TO vepna_migrate' in bootstrap
    assert "ALTER ROLE %I" not in bootstrap
    assert "POSTGRES_USER: postgres" in compose
    assert "VEPNA_MIGRATE_DB_PASSWORD" in compose


def test_ai_tutor_migration_is_tenant_isolated_and_append_only() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0005_ai_tutor.py"
    source = migration.read_text(encoding="utf-8")
    for table in ("ai_conversations", "ai_messages", "ai_usage"):
        assert f'"{table}"' in source
    assert 'down_revision: Union[str, None] = "0004_product_workflow"' in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "NULLIF(current_setting('app.org_id', true), '')" in source
    assert "REVOKE UPDATE, DELETE ON ai_messages, ai_usage FROM vepna_app" in source


def test_notifications_migration_enforces_tenant_and_recipient_isolation() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0006_notifications.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision: Union[str, None] = "0005_ai_tutor"' in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "current_setting('app.org_id', true)" in source
    assert "current_setting('app.membership_id', true)" in source
    assert "notifications_select_own" in source
    assert "notifications_update_own" in source
    assert "uq_notifications_recipient_dedupe" in source
    assert "REVOKE DELETE ON notifications FROM vepna_app" in source


def test_admin_member_lifecycle_migration_is_linear_and_tenant_isolated() -> None:
    migration = (
        Path(__file__).parents[2] / "alembic" / "versions" / "0007_admin_member_lifecycle.py"
    )
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision: Union[str, None] = "0006_notifications"' in source
    assert "member_activation_tokens" in source
    assert "activated_at" in source
    assert "deactivated_at" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "current_setting('app.org_id', true)" in source
    assert "ix_memberships_org_role_active" in source


def test_platform_control_migration_is_linear_and_preserves_rls() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0008_platform_control.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision: Union[str, None] = "0007_admin_member_lifecycle"' in source
    assert "platform_operators" in source
    assert "platform_user_controls" in source
    assert "platform_audit_events" in source
    assert "platform_elevated_until" in source
    assert "vepna_is_platform_operator" in source
    assert "vepna_account_is_allowed" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "REVOKE ALL ON platform_operators FROM vepna_app" in source
    assert "REVOKE ALL ON FUNCTION vepna_is_platform_operator(uuid) FROM PUBLIC" in source
    assert 'for table in ("memberships", "sessions")' in source
    assert '"FOR UPDATE USING (vepna_platform_authorized()) "' in source


def test_account_recovery_mfa_migration_is_linear_and_fail_closed() -> None:
    migration = Path(__file__).parents[2] / "alembic" / "versions" / "0009_account_recovery_mfa.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision: Union[str, None] = "0008_platform_control"' in source
    assert "password_reset_tokens" in source
    assert "platform_mfa_factors" in source
    assert "token_hash" in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "vepna_complete_password_reset" in source
    assert "SECURITY DEFINER" in source
    assert "REVOKE ALL ON FUNCTION" in source


def test_operations_hq_migration_adds_narrow_webauthn_rls() -> None:
    migration = (
        Path(__file__).parents[2] / "alembic" / "versions" / "0010_operations_hq_webauthn.py"
    )
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision: str | None = "0009_account_recovery_mfa"' in source
    assert "platform_credentials" in source
    assert "platform_webauthn_challenges" in source
    assert "CREATE POLICY platform_operators_self" in source
    assert "GRANT SELECT ON platform_operators TO vepna_app" in source
    assert "GRANT UPDATE (bootstrap_allowed, bootstrap_completed_at)" in source
    assert "platform_primary_verified_until" in source
    assert "sessions_platform_insert" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "user_id::text = NULLIF(current_setting('app.platform_operator_id'" in source
