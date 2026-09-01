"""Add private, tenant-isolated in-app notifications."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0006_notifications"
down_revision: Union[str, None] = "0005_ai_tutor"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("recipient_membership_id", _uuid(), nullable=False),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.String(length=1000), nullable=False),
        sa.Column("related_entity_type", sa.String(length=32), nullable=True),
        sa.Column("related_entity_id", _uuid(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id", "recipient_membership_id"],
            ["memberships.organization_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_notifications_recipient_membership",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_notifications_org_id"),
        sa.UniqueConstraint(
            "organization_id",
            "recipient_membership_id",
            "dedupe_key",
            name="uq_notifications_recipient_dedupe",
        ),
        sa.CheckConstraint(
            "type IN ('ASSIGNMENT_PUBLISHED', 'SUBMISSION_CREATED', 'SUBMISSION_GRADED')",
            name="ck_notifications_type",
        ),
        sa.CheckConstraint(
            "(related_entity_type IS NULL) = (related_entity_id IS NULL)",
            name="ck_notifications_related_pair",
        ),
    )
    op.create_index(
        "ix_notifications_recipient_created",
        "notifications",
        ["organization_id", "recipient_membership_id", "created_at"],
    )
    op.create_index(
        "ix_notifications_recipient_unread",
        "notifications",
        ["organization_id", "recipient_membership_id"],
        postgresql_where=sa.text("read_at IS NULL"),
    )

    op.execute(sa.text("ALTER TABLE notifications ENABLE ROW LEVEL SECURITY"))
    op.execute(sa.text("ALTER TABLE notifications FORCE ROW LEVEL SECURITY"))
    tenant_predicate = (
        "organization_id::text = NULLIF(current_setting('app.org_id', true), '')"
    )
    recipient_predicate = (
        "recipient_membership_id::text = "
        "NULLIF(current_setting('app.membership_id', true), '')"
    )
    own_predicate = f"({tenant_predicate}) AND ({recipient_predicate})"
    op.execute(
        sa.text(
            f"CREATE POLICY notifications_select_own ON notifications "
            f"FOR SELECT USING ({own_predicate})"
        )
    )
    op.execute(
        sa.text(
            f"CREATE POLICY notifications_update_own ON notifications "
            f"FOR UPDATE USING ({own_predicate}) WITH CHECK ({own_predicate})"
        )
    )
    # Notifications are emitted only by trusted domain services. The runtime
    # role may address another member inside the already selected tenant, but
    # can never forge a different organization through this policy.
    op.execute(
        sa.text(
            f"CREATE POLICY notifications_insert_tenant ON notifications "
            f"FOR INSERT WITH CHECK ({tenant_predicate})"
        )
    )
    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    GRANT SELECT, INSERT, UPDATE ON notifications TO vepna_app;
                    REVOKE DELETE ON notifications FROM vepna_app;
                END IF;
            END $$"""
        )
    )


def downgrade() -> None:
    op.drop_table("notifications")
