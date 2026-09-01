"""Add persistent tenant-isolated AI tutor conversations and usage.

Conversation ownership is enforced in application policy while PostgreSQL RLS
provides the independent organization boundary. Messages and usage records are
append-only for the runtime role.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0005_ai_tutor"
down_revision: Union[str, None] = "0004_product_workflow"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "ai_conversations",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("owner_user_id", _uuid(), nullable=False),
        sa.Column("assignment_id", _uuid(), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "owner_user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_ai_conversations_owner_membership",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "assignment_id"],
            ["assignments.organization_id", "assignments.id"],
            ondelete="RESTRICT",
            name="fk_ai_conversations_assignment",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_ai_conversations_org_id"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')", name="ck_ai_conversations_status"
        ),
    )
    op.create_index(
        "ix_ai_conversations_org_owner_updated",
        "ai_conversations",
        ["organization_id", "owner_user_id", "updated_at"],
    )

    op.create_table(
        "ai_messages",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("conversation_id", _uuid(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "conversation_id"],
            ["ai_conversations.organization_id", "ai_conversations.id"],
            ondelete="CASCADE",
            name="fk_ai_messages_conversation",
        ),
        sa.CheckConstraint("role IN ('USER', 'ASSISTANT')", name="ck_ai_messages_role"),
        sa.CheckConstraint(
            "char_length(content) BETWEEN 1 AND 64000", name="ck_ai_messages_content"
        ),
        sa.CheckConstraint(
            "tokens_in >= 0 AND tokens_out >= 0", name="ck_ai_messages_tokens"
        ),
        sa.CheckConstraint("latency_ms >= 0", name="ck_ai_messages_latency"),
    )
    op.create_index(
        "ix_ai_messages_org_conversation_created",
        "ai_messages",
        ["organization_id", "conversation_id", "created_at"],
    )

    op.create_table(
        "ai_usage",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("user_id", _uuid(), nullable=False),
        sa.Column("conversation_id", _uuid(), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_ai_usage_user_membership",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "conversation_id"],
            ["ai_conversations.organization_id", "ai_conversations.id"],
            ondelete="CASCADE",
            name="fk_ai_usage_conversation",
        ),
        sa.CheckConstraint("tokens_in >= 0 AND tokens_out >= 0", name="ck_ai_usage_tokens"),
        sa.CheckConstraint("latency_ms >= 0", name="ck_ai_usage_latency"),
    )
    op.create_index("ix_ai_usage_org_created", "ai_usage", ["organization_id", "created_at"])
    op.create_index(
        "ix_ai_usage_org_user_created",
        "ai_usage",
        ["organization_id", "user_id", "created_at"],
    )

    for table in ("ai_conversations", "ai_messages", "ai_usage"):
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""CREATE POLICY {table}_tenant_isolation ON {table}
                USING (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))
                WITH CHECK (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))"""
            )
        )

    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    GRANT SELECT, INSERT, UPDATE ON ai_conversations TO vepna_app;
                    GRANT SELECT, INSERT ON ai_messages, ai_usage TO vepna_app;
                    REVOKE UPDATE, DELETE ON ai_messages, ai_usage FROM vepna_app;
                END IF;
            END $$"""
        )
    )


def downgrade() -> None:
    op.drop_table("ai_usage")
    op.drop_table("ai_messages")
    op.drop_table("ai_conversations")
