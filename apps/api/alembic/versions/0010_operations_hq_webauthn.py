"""Add independent operator sessions and WebAuthn vault credentials."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_operations_hq_webauthn"
down_revision: str | None = "0009_account_recovery_mfa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column(
        "platform_operators",
        sa.Column("bootstrap_allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "platform_operators",
        sa.Column("bootstrap_completed_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "platform_credentials",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("user_id", _uuid(), nullable=False),
        sa.Column("credential_id", sa.LargeBinary(), nullable=False, unique=True),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("sign_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("transports", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("device_type", sa.String(32), nullable=False),
        sa.Column("backed_up", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["user_id"], ["platform_operators.user_id"], ondelete="CASCADE"),
        sa.CheckConstraint("sign_count >= 0", name="ck_platform_credentials_sign_count"),
    )
    op.create_index(
        "ix_platform_credentials_user_active",
        "platform_credentials",
        ["user_id"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.alter_column("sessions", "organization_id", existing_type=_uuid(), nullable=True)
    op.add_column(
        "sessions", sa.Column("platform_primary_verified_until", sa.DateTime(timezone=True))
    )
    op.add_column("sessions", sa.Column("platform_credential_id", _uuid()))
    op.create_foreign_key(
        "fk_sessions_platform_credential",
        "sessions",
        "platform_credentials",
        ["platform_credential_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.execute(sa.text("UPDATE sessions SET platform_elevated_until = NULL"))

    op.create_table(
        "platform_webauthn_challenges",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("user_id", _uuid(), nullable=False),
        sa.Column("session_id", _uuid(), nullable=False),
        sa.Column("purpose", sa.String(24), nullable=False),
        sa.Column("challenge", sa.LargeBinary(32), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["platform_operators.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "purpose IN ('REGISTRATION', 'AUTHENTICATION')",
            name="ck_platform_webauthn_challenge_purpose",
        ),
    )
    op.create_index(
        "ix_platform_webauthn_challenge_expires", "platform_webauthn_challenges", ["expires_at"]
    )
    op.create_index(
        "uq_platform_webauthn_active_purpose",
        "platform_webauthn_challenges",
        ["session_id", "purpose"],
        unique=True,
        postgresql_where=sa.text("used_at IS NULL"),
    )

    # The authorization-source table remains hidden from ordinary callers. A
    # platform transaction may read only its server-selected operator row and
    # may update only the two one-time bootstrap columns. RLS is intentionally
    # not forced here: the SECURITY DEFINER authorization predicate introduced
    # in 0008 must be able to inspect this table without recursing into its own
    # policy.
    op.execute(sa.text("ALTER TABLE platform_operators ENABLE ROW LEVEL SECURITY"))
    op.execute(
        sa.text(
            """CREATE POLICY platform_operators_self ON platform_operators
            USING (
                vepna_platform_authorized()
                AND user_id::text = NULLIF(
                    current_setting('app.platform_operator_id', true), ''
                )
            )
            WITH CHECK (
                vepna_platform_authorized()
                AND user_id::text = NULLIF(
                    current_setting('app.platform_operator_id', true), ''
                )
            )"""
        )
    )

    for table in ("platform_credentials", "platform_webauthn_challenges"):
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""CREATE POLICY {table}_operator ON {table}
                USING (
                    vepna_platform_authorized()
                    AND user_id::text = NULLIF(
                        current_setting('app.platform_operator_id', true), ''
                    )
                )
                WITH CHECK (
                    vepna_platform_authorized()
                    AND user_id::text = NULLIF(
                        current_setting('app.platform_operator_id', true), ''
                    )
                )"""
            )
        )

    op.execute(
        sa.text(
            """CREATE POLICY sessions_platform_insert ON sessions
            FOR INSERT WITH CHECK (
                vepna_platform_authorized()
                AND organization_id IS NULL
                AND user_id::text = NULLIF(current_setting('app.platform_operator_id', true), '')
            )"""
        )
    )
    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    GRANT SELECT ON platform_operators TO vepna_app;
                    GRANT UPDATE (bootstrap_allowed, bootstrap_completed_at)
                        ON platform_operators TO vepna_app;
                    GRANT SELECT, INSERT, UPDATE, DELETE ON platform_credentials TO vepna_app;
                    GRANT SELECT, INSERT, UPDATE, DELETE
                        ON platform_webauthn_challenges TO vepna_app;
                END IF;
            END $$"""
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM sessions WHERE organization_id IS NULL"))
    op.execute(sa.text("DROP POLICY IF EXISTS sessions_platform_insert ON sessions"))
    op.drop_table("platform_webauthn_challenges")
    op.drop_constraint("fk_sessions_platform_credential", "sessions", type_="foreignkey")
    op.drop_column("sessions", "platform_credential_id")
    op.drop_column("sessions", "platform_primary_verified_until")
    op.alter_column("sessions", "organization_id", existing_type=_uuid(), nullable=False)
    op.drop_table("platform_credentials")
    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    REVOKE UPDATE (bootstrap_allowed, bootstrap_completed_at)
                        ON platform_operators FROM vepna_app;
                    REVOKE SELECT ON platform_operators FROM vepna_app;
                END IF;
            END $$"""
        )
    )
    op.execute(sa.text("DROP POLICY IF EXISTS platform_operators_self ON platform_operators"))
    op.execute(sa.text("ALTER TABLE platform_operators DISABLE ROW LEVEL SECURITY"))
    op.drop_column("platform_operators", "bootstrap_completed_at")
    op.drop_column("platform_operators", "bootstrap_allowed")
