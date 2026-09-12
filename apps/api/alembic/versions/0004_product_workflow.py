"""Complete assignment publication, review metadata and session RLS.

Existing assignments remain published to preserve visible learning content.
New assignments default to drafts and must cross an explicit publish boundary.
Sessions become tenant-RLS protected; legacy sessions are revoked because they
predate the organization selector cookie required for the RLS-safe lookup.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0004_product_workflow"
down_revision: Union[str, None] = "0003_session_security"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column(
        "assignments",
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'PUBLISHED'"),
        ),
    )
    op.add_column(
        "assignments",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(sa.text("UPDATE assignments SET published_at = created_at"))
    op.create_check_constraint(
        "ck_assignments_status",
        "assignments",
        "status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')",
    )
    op.create_index(
        "ix_assignments_org_class_status",
        "assignments",
        ["organization_id", "class_id", "status"],
    )
    op.alter_column(
        "assignments",
        "status",
        existing_type=sa.String(length=16),
        server_default=sa.text("'DRAFT'"),
    )

    op.add_column(
        "submissions",
        sa.Column("reviewed_by_user_id", _uuid(), nullable=True),
    )
    op.add_column(
        "submissions",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_submissions_reviewer_membership",
        "submissions",
        "memberships",
        ["organization_id", "reviewed_by_user_id"],
        ["organization_id", "user_id"],
        ondelete="RESTRICT",
    )

    op.execute(sa.text("UPDATE sessions SET revoked_at = COALESCE(revoked_at, now())"))
    op.execute(sa.text("ALTER TABLE sessions ENABLE ROW LEVEL SECURITY"))
    op.execute(sa.text("ALTER TABLE sessions FORCE ROW LEVEL SECURITY"))
    op.execute(
        sa.text(
            """CREATE POLICY sessions_tenant_isolation ON sessions
            USING (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))
            WITH CHECK (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))"""
        )
    )
    op.create_index(
        "ix_sessions_org_active_token",
        "sessions",
        ["organization_id", "token_hash"],
        postgresql_where=sa.text("revoked_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_sessions_org_active_token", table_name="sessions")
    op.execute(sa.text("DROP POLICY IF EXISTS sessions_tenant_isolation ON sessions"))
    op.execute(sa.text("ALTER TABLE sessions NO FORCE ROW LEVEL SECURITY"))
    op.execute(sa.text("ALTER TABLE sessions DISABLE ROW LEVEL SECURITY"))

    op.drop_constraint(
        "fk_submissions_reviewer_membership", "submissions", type_="foreignkey"
    )
    op.drop_column("submissions", "reviewed_at")
    op.drop_column("submissions", "reviewed_by_user_id")

    op.drop_index("ix_assignments_org_class_status", table_name="assignments")
    op.drop_constraint("ck_assignments_status", "assignments", type_="check")
    op.drop_column("assignments", "published_at")
    op.drop_column("assignments", "status")
