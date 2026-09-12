"""Add the independently authorized platform-control security boundary.

The runtime role never receives direct access to ``platform_operators``.
Narrow SECURITY DEFINER predicates establish platform authorization and global
account eligibility; all mutable platform data remains protected by RLS.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0008_platform_control"
down_revision: Union[str, None] = "0007_admin_member_lifecycle"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column(
        "sessions",
        sa.Column("platform_elevated_until", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "platform_operators",
        sa.Column("user_id", _uuid(), primary_key=True, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
    )
    op.create_table(
        "platform_user_controls",
        sa.Column("user_id", _uuid(), primary_key=True, nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("reason", sa.String(length=1000), nullable=True),
        sa.Column("suspended_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by_user_id", _uuid(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.CheckConstraint(
            "state IN ('ACTIVE', 'SUSPENDED', 'BLOCKED', 'DEACTIVATED', "
            "'DELETION_PENDING')",
            name="ck_platform_user_controls_state",
        ),
        sa.CheckConstraint(
            "(state = 'SUSPENDED') OR suspended_until IS NULL",
            name="ck_platform_user_controls_suspension",
        ),
    )
    op.create_index(
        "ix_platform_user_controls_state_updated",
        "platform_user_controls",
        ["state", "updated_at"],
    )
    op.create_table(
        "platform_audit_events",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("actor_user_id", _uuid(), nullable=False),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("target_type", sa.String(length=80), nullable=False),
        sa.Column("target_id", sa.String(length=120), nullable=True),
        sa.Column("target_organization_id", _uuid(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["target_organization_id"], ["organizations.id"], ondelete="SET NULL"
        ),
    )
    op.create_index("ix_platform_audit_created", "platform_audit_events", ["created_at"])
    op.create_index(
        "ix_platform_audit_action_created", "platform_audit_events", ["action", "created_at"]
    )
    op.create_index(
        "ix_platform_audit_target", "platform_audit_events", ["target_type", "target_id"]
    )

    # Authorization source. The app can ask a yes/no question but can never
    # enumerate or modify platform operators.
    op.execute(
        sa.text(
            """CREATE FUNCTION vepna_is_platform_operator(p_user_id uuid)
            RETURNS boolean
            LANGUAGE sql
            STABLE
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT EXISTS (
                    SELECT 1 FROM public.platform_operators
                    WHERE user_id = p_user_id AND is_active = true AND revoked_at IS NULL
                )
            $$"""
        )
    )
    op.execute(
        sa.text(
            """CREATE FUNCTION vepna_platform_authorized()
            RETURNS boolean
            LANGUAGE sql
            STABLE
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT public.vepna_is_platform_operator(
                    NULLIF(current_setting('app.platform_operator_id', true), '')::uuid
                )
            $$"""
        )
    )
    op.execute(
        sa.text(
            """CREATE FUNCTION vepna_account_is_allowed(p_user_id uuid)
            RETURNS boolean
            LANGUAGE sql
            STABLE
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                SELECT NOT EXISTS (
                    SELECT 1 FROM public.platform_user_controls
                    WHERE user_id = p_user_id
                      AND NOT (
                        state = 'ACTIVE'
                        OR (state = 'SUSPENDED' AND suspended_until IS NOT NULL
                            AND suspended_until <= now())
                      )
                )
            $$"""
        )
    )

    for table in ("platform_user_controls", "platform_audit_events"):
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
    op.execute(
        sa.text(
            """CREATE POLICY platform_user_controls_operator ON platform_user_controls
            USING (vepna_platform_authorized())
            WITH CHECK (vepna_platform_authorized())"""
        )
    )
    op.execute(
        sa.text(
            """CREATE POLICY platform_audit_select ON platform_audit_events
            FOR SELECT USING (vepna_platform_authorized())"""
        )
    )
    op.execute(
        sa.text(
            """CREATE POLICY platform_audit_insert ON platform_audit_events
            FOR INSERT WITH CHECK (
                vepna_platform_authorized()
                AND actor_user_id::text = NULLIF(
                    current_setting('app.platform_operator_id', true), ''
                )
            )"""
        )
    )

    # Platform operators receive narrowly scoped RLS paths on the few existing
    # tables needed for global operations. Tenant policies remain enabled and
    # unchanged for every ordinary request.
    for table in ("memberships", "sessions", "audit_logs", "school_classes"):
        op.execute(
            sa.text(
                f"CREATE POLICY {table}_platform_select ON {table} "
                "FOR SELECT USING (vepna_platform_authorized())"
            )
        )
    for table in ("memberships", "sessions"):
        op.execute(
            sa.text(
                f"CREATE POLICY {table}_platform_update ON {table} "
                "FOR UPDATE USING (vepna_platform_authorized()) "
                "WITH CHECK (vepna_platform_authorized())"
            )
        )
    for table in ("class_memberships", "teacher_class_assignments"):
        op.execute(
            sa.text(
                f"CREATE POLICY {table}_platform_delete ON {table} "
                "FOR DELETE USING (vepna_platform_authorized())"
            )
        )

    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    REVOKE ALL ON platform_operators FROM vepna_app;
                    GRANT SELECT, INSERT, UPDATE ON platform_user_controls TO vepna_app;
                    GRANT SELECT, INSERT ON platform_audit_events TO vepna_app;
                    REVOKE UPDATE, DELETE ON platform_audit_events FROM vepna_app;
                END IF;
            END $$"""
        )
    )
    op.execute(
        sa.text(
            """REVOKE ALL ON FUNCTION vepna_is_platform_operator(uuid) FROM PUBLIC;
            REVOKE ALL ON FUNCTION vepna_platform_authorized() FROM PUBLIC;
            REVOKE ALL ON FUNCTION vepna_account_is_allowed(uuid) FROM PUBLIC"""
        )
    )
    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    GRANT EXECUTE ON FUNCTION vepna_is_platform_operator(uuid) TO vepna_app;
                    GRANT EXECUTE ON FUNCTION vepna_platform_authorized() TO vepna_app;
                    GRANT EXECUTE ON FUNCTION vepna_account_is_allowed(uuid) TO vepna_app;
                END IF;
            END $$"""
        )
    )


def downgrade() -> None:
    for table in ("class_memberships", "teacher_class_assignments"):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {table}_platform_delete ON {table}"))
    for table in ("memberships", "sessions"):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {table}_platform_update ON {table}"))
    for table in ("memberships", "sessions", "audit_logs", "school_classes"):
        op.execute(sa.text(f"DROP POLICY IF EXISTS {table}_platform_select ON {table}"))
    op.execute(
        sa.text(
            "DROP POLICY IF EXISTS platform_user_controls_operator "
            "ON platform_user_controls"
        )
    )
    op.execute(
        sa.text("DROP POLICY IF EXISTS platform_audit_select ON platform_audit_events")
    )
    op.execute(
        sa.text("DROP POLICY IF EXISTS platform_audit_insert ON platform_audit_events")
    )
    op.execute(sa.text("DROP FUNCTION vepna_account_is_allowed(uuid)"))
    op.execute(sa.text("DROP FUNCTION vepna_platform_authorized()"))
    op.execute(sa.text("DROP FUNCTION vepna_is_platform_operator(uuid)"))
    op.drop_table("platform_audit_events")
    op.drop_table("platform_user_controls")
    op.drop_table("platform_operators")
    op.drop_column("sessions", "platform_elevated_until")
