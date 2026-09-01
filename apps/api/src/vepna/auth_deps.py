"""FastAPI dependencies for authenticated, tenant-scoped requests."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import func, select

from vepna.auth import (
    SessionPrincipal,
    csrf_cookie_name,
    hash_session_token,
    organization_cookie_name,
    session_cookie_name,
    session_is_expired,
)
from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import AuthenticationError, CsrfError
from vepna.models import AuditLog, AuthSession, Membership, Organization, User

_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _validate_session_csrf(request: Request, auth_session: AuthSession) -> None:
    """Bind the double-submit value to the authenticated server-side session."""
    if request.method not in _UNSAFE_METHODS:
        return
    settings = get_settings()
    cookie_token = request.cookies.get(csrf_cookie_name(settings), "")
    header_token = request.headers.get("X-CSRF-Token", "")
    if (
        not cookie_token
        or not header_token
        or len(cookie_token) > 512
        or not secrets.compare_digest(cookie_token, header_token)
        or not secrets.compare_digest(
            hash_session_token(cookie_token),
            auth_session.csrf_token_hash,
        )
    ):
        raise CsrfError()


async def get_current_principal(request: Request) -> SessionPrincipal:
    """Resolve the opaque cookie and membership in one transaction.

    The organization selector cookie sets the RLS context before the session
    lookup. Authentication succeeds only when the opaque token belongs to the
    same organization, so the selector is never trusted as identity.
    """
    settings = get_settings()
    token = request.cookies.get(session_cookie_name(settings))
    token_hash = hash_session_token(token or "")
    organization_selector = request.cookies.get(organization_cookie_name(settings), "")
    try:
        selected_organization_id = UUID(organization_selector)
    except (ValueError, AttributeError):
        selected_organization_id = None
    if not token_hash or selected_organization_id is None:
        raise AuthenticationError()

    now = datetime.now(UTC)
    principal: SessionPrincipal | None = None
    reject_after_commit = False
    async with db_session(selected_organization_id) as session:
        auth_session = await session.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_hash,
                AuthSession.organization_id == selected_organization_id,
                AuthSession.revoked_at.is_(None),
            )
        )
        if auth_session is None:
            raise AuthenticationError()

        if session_is_expired(
            settings,
            expires_at=auth_session.expires_at,
            last_seen_at=auth_session.last_seen_at,
            now=now,
        ):
            auth_session.revoked_at = now
            session.add(
                AuditLog(
                    organization_id=auth_session.organization_id,
                    actor_user_id=auth_session.user_id,
                    action="auth.session_expired",
                    resource_type="session",
                    resource_id=str(auth_session.id),
                    event_metadata={},
                )
            )
            reject_after_commit = True
        else:
            _validate_session_csrf(request, auth_session)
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
            account_allowed = bool(
                await session.scalar(select(func.vepna_account_is_allowed(auth_session.user_id)))
            )
            if row is None or not account_allowed:
                auth_session.revoked_at = now
                session.add(
                    AuditLog(
                        organization_id=auth_session.organization_id,
                        actor_user_id=auth_session.user_id,
                        action="auth.session_revoked",
                        resource_type="session",
                        resource_id=str(auth_session.id),
                        event_metadata={"reason": "inactive_identity_or_membership"},
                    )
                )
                reject_after_commit = True
            else:
                user, membership = row
                if now - auth_session.last_seen_at >= timedelta(
                    seconds=settings.session_touch_interval_seconds
                ):
                    auth_session.last_seen_at = now
                principal = SessionPrincipal(
                    session_id=auth_session.id,
                    user_id=user.id,
                    organization_id=auth_session.organization_id,
                    role=membership.role,
                    expires_at=auth_session.expires_at,
                )

    if reject_after_commit or principal is None:
        raise AuthenticationError()
    request.state.security_principal = principal
    return principal


CurrentPrincipal = Annotated[SessionPrincipal, Depends(get_current_principal)]
