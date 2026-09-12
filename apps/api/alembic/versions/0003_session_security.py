"""Bind CSRF tokens to sessions and revoke legacy unbound sessions.

Existing opaque sessions cannot be assigned a trustworthy CSRF secret after
the fact. The migration therefore revokes them before making the new hash
column mandatory. This intentionally signs users out once during deployment;
tenant data and credentials are unaffected.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_session_security"
down_revision: Union[str, None] = "0002_learning_domain"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("csrf_token_hash", sa.LargeBinary(length=32)))
    op.execute(
        sa.text(
            """UPDATE sessions
            SET revoked_at = COALESCE(revoked_at, now()),
                csrf_token_hash = decode(repeat('00', 32), 'hex')
            WHERE csrf_token_hash IS NULL"""
        )
    )
    op.alter_column("sessions", "csrf_token_hash", nullable=False)


def downgrade() -> None:
    op.drop_column("sessions", "csrf_token_hash")
