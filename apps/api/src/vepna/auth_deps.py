"""FastAPI dependencies for authenticated, tenant-scoped requests."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select, text

from vepna.auth import (
    SessionPrincipal,
    hash_session_token,
    session_cookie_name,
    session_is_expired,
)
from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import AuthenticationError
from vepna.models import AuthSession, Membership, Organization, User


async def get_current_principal(request: Request) -> SessionPrincipal:
    """Resolve the opaque cookie and membership in one transaction.

    The session stores organization_id so the transaction can set the tenant
    GUC before reading the RLS-protected membership row. No client-supplied
    organization or role is trusted.
    """
    settings = get_settings()
    token = request.cookies.get(session_cookie_name(settings))
    token_hash = hash_session_token(token or "")
    if not token_hash:
        raise AuthenticationError()

    now = datetime.now(UTC)
    async with db_session() as session:
        auth_session = await session.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_hash,
                AuthSession.revoked_at.is_(None),
            )
        )
        if auth_session is None or session_is_expired(
            settings,
            expires_at=auth_session.expires_at,
            last_seen_at=auth_session.last_seen_at,
            now=now,
        ):
            raise AuthenticationError()

        await session.execute(
            text("SELECT set_config('app.org_id', :org_id, true)"),
            {"org_id": str(auth_session.organization_id)},
        )
        row = (
            await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .join(Organization, Organization.id == Membership.organization_id)
                .where(
                    User.id == auth_session.user_id,
                    User.is_active.is_(True),
                    Organization.status == "ACTIVE",
                    Membership.organization_id == auth_session.organization_id,
                    Membership.is_active.is_(True),
                )
            )
        ).one_or_none()
        if row is None:
            raise AuthenticationError()

        user, membership = row
        auth_session.last_seen_at = now
        return SessionPrincipal(
            session_id=auth_session.id,
            user_id=user.id,
            organization_id=auth_session.organization_id,
            role=membership.role,
            expires_at=auth_session.expires_at,
        )


CurrentPrincipal = Annotated[SessionPrincipal, Depends(get_current_principal)]
