"""Add transactional recovery state and encrypted platform TOTP factors.

Activation and password-reset capabilities remain purpose-separated. Tenant
tokens use forced RLS; platform MFA rows are visible only through the existing
independent platform-operator predicate.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0009_account_recovery_mfa"
down_revision: Union[str, None] = "0008_platform_control"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def _delivery_columns(table: str, *, constraint_name: str) -> None:
    op.add_column(table, sa.Column("revoked_at", sa.DateTime(timezone=True)))
    op.add_column(
        table,
        sa.Column(
            "delivery_status",
            sa.String(length=16),
            nullable=False,
            server_default="PENDING",
        ),
    )
    op.add_column(table, sa.Column("delivery_last_attempt_at", sa.DateTime(timezone=True)))
    op.add_column(table, sa.Column("delivery_error_code", sa.String(length=64)))
    op.create_check_constraint(
        constraint_name,
        table,
        "delivery_status IN ('PENDING', 'ACCEPTED', 'FAILED')",
    )


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    _delivery_columns(
        "member_activation_tokens",
        constraint_name="ck_member_activation_delivery_status",
    )
    op.drop_index(
        "ix_member_activation_org_user_active", table_name="member_activation_tokens"
    )
    op.execute(
        sa.text(
            """WITH ranked AS (
                SELECT id,
                       row_number() OVER (
                           PARTITION BY organization_id, user_id
                           ORDER BY created_at DESC, id DESC
                       ) AS position
                FROM member_activation_tokens
                WHERE used_at IS NULL AND revoked_at IS NULL
            )
            UPDATE member_activation_tokens AS token
            SET revoked_at = now()
            FROM ranked
            WHERE token.id = ranked.id AND ranked.position > 1"""
        )
    )
    op.create_index(
        "ix_member_activation_org_user_active",
        "member_activation_tokens",
        ["organization_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL AND revoked_at IS NULL"),
    )

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("user_id", _uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(length=32), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("delivery_status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column("delivery_last_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("delivery_error_code", sa.String(length=64)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_password_reset_membership",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('PENDING', 'ACCEPTED', 'FAILED')",
            name="ck_password_reset_delivery_status",
        ),
    )
    op.create_index(
        "ix_password_reset_org_user_active",
        "password_reset_tokens",
        ["organization_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL AND revoked_at IS NULL"),
    )
    op.create_index("ix_password_reset_expires", "password_reset_tokens", ["expires_at"])

    op.create_table(
        "platform_mfa_factors",
        sa.Column("user_id", _uuid(), primary_key=True, nullable=False),
        sa.Column("secret_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("pending_expires_at", sa.DateTime(timezone=True)),
        sa.Column("enabled_at", sa.DateTime(timezone=True)),
        sa.Column("last_used_step", sa.BigInteger()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["platform_operators.user_id"], ondelete="CASCADE"
        ),
    )
    op.create_table(
        "platform_mfa_recovery_codes",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", _uuid(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(length=32), nullable=False, unique=True),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["platform_mfa_factors.user_id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_platform_mfa_recovery_user_unused",
        "platform_mfa_recovery_codes",
        ["user_id"],
        postgresql_where=sa.text("used_at IS NULL"),
    )

    for table in ("password_reset_tokens",):
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""CREATE POLICY {table}_tenant_isolation ON {table}
                USING (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))
                WITH CHECK (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))"""
            )
        )
    for table in ("platform_mfa_factors", "platform_mfa_recovery_codes"):
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""CREATE POLICY {table}_operator ON {table}
                USING (vepna_platform_authorized())
                WITH CHECK (vepna_platform_authorized())"""
            )
        )

    op.execute(
        sa.text(
            """CREATE FUNCTION vepna_complete_password_reset(
                p_organization_id uuid, p_token_hash bytea,
                p_password_hash text, p_now timestamptz
            ) RETURNS TABLE(user_id uuid, organization_id uuid, revoked_count integer)
            LANGUAGE plpgsql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
            DECLARE
                selected public.password_reset_tokens%ROWTYPE;
                revoked integer;
            BEGIN
                SELECT * INTO selected
                FROM public.password_reset_tokens AS reset_token
                WHERE reset_token.organization_id = p_organization_id
                  AND reset_token.token_hash = p_token_hash
                  AND reset_token.used_at IS NULL
                  AND reset_token.revoked_at IS NULL
                  AND reset_token.expires_at > p_now
                FOR UPDATE;
                IF NOT FOUND THEN
                    RETURN;
                END IF;

                UPDATE public.users
                SET password_hash = p_password_hash,
                    must_change_password = false
                WHERE id = selected.user_id AND is_active = true;
                IF NOT FOUND THEN
                    RETURN;
                END IF;

                UPDATE public.password_reset_tokens AS reset_token
                SET used_at = p_now
                WHERE reset_token.id = selected.id;
                UPDATE public.password_reset_tokens AS reset_token
                SET revoked_at = COALESCE(reset_token.revoked_at, p_now)
                WHERE reset_token.user_id = selected.user_id
                  AND reset_token.id <> selected.id
                  AND reset_token.used_at IS NULL;
                UPDATE public.sessions AS user_session
                SET revoked_at = COALESCE(user_session.revoked_at, p_now),
                    platform_elevated_until = NULL
                WHERE user_session.user_id = selected.user_id
                  AND user_session.revoked_at IS NULL;
                GET DIAGNOSTICS revoked = ROW_COUNT;
                RETURN QUERY SELECT selected.user_id, selected.organization_id, revoked;
            END
            $$"""
        )
    )
    op.execute(
        sa.text(
            """CREATE FUNCTION vepna_revoke_user_sessions(
                p_user_id uuid, p_except_session_id uuid, p_now timestamptz
            ) RETURNS integer
            LANGUAGE sql
            SECURITY DEFINER
            SET search_path = pg_catalog, public
            AS $$
                WITH revoked AS (
                    UPDATE public.sessions
                    SET revoked_at = p_now, platform_elevated_until = NULL
                    WHERE user_id = p_user_id
                      AND id <> p_except_session_id
                      AND revoked_at IS NULL
                    RETURNING 1
                )
                SELECT count(*)::integer FROM revoked
            $$"""
        )
    )

    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    GRANT SELECT, INSERT, UPDATE ON password_reset_tokens TO vepna_app;
                    GRANT SELECT, INSERT, UPDATE, DELETE ON platform_mfa_factors TO vepna_app;
                    GRANT SELECT, INSERT, UPDATE, DELETE ON platform_mfa_recovery_codes TO vepna_app;
                    GRANT UPDATE (must_change_password) ON users TO vepna_app;
                    GRANT EXECUTE ON FUNCTION
                        vepna_complete_password_reset(uuid, bytea, text, timestamptz)
                        TO vepna_app;
                    GRANT EXECUTE ON FUNCTION
                        vepna_revoke_user_sessions(uuid, uuid, timestamptz)
                        TO vepna_app;
                END IF;
            END $$"""
        )
    )
    op.execute(
        sa.text(
            "REVOKE ALL ON FUNCTION "
            "vepna_complete_password_reset(uuid, bytea, text, timestamptz) "
            "FROM PUBLIC"
        )
    )
    op.execute(
        sa.text(
            "REVOKE ALL ON FUNCTION vepna_revoke_user_sessions(uuid, uuid, timestamptz) "
            "FROM PUBLIC"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DROP FUNCTION IF EXISTS vepna_revoke_user_sessions(uuid, uuid, timestamptz)"
        )
    )
    op.execute(
        sa.text(
            "DROP FUNCTION IF EXISTS "
            "vepna_complete_password_reset(uuid, bytea, text, timestamptz)"
        )
    )
    op.drop_table("platform_mfa_recovery_codes")
    op.drop_table("platform_mfa_factors")
    op.drop_table("password_reset_tokens")
    op.drop_index(
        "ix_member_activation_org_user_active", table_name="member_activation_tokens"
    )
    op.create_index(
        "ix_member_activation_org_user_active",
        "member_activation_tokens",
        ["organization_id", "user_id"],
        unique=False,
        postgresql_where=sa.text("used_at IS NULL"),
    )
    op.drop_constraint(
        "ck_member_activation_delivery_status", "member_activation_tokens", type_="check"
    )
    op.drop_column("member_activation_tokens", "delivery_error_code")
    op.drop_column("member_activation_tokens", "delivery_last_attempt_at")
    op.drop_column("member_activation_tokens", "delivery_status")
    op.drop_column("member_activation_tokens", "revoked_at")
    op.drop_column("users", "must_change_password")
