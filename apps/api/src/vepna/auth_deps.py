"""FastAPI dependencies for authenticated, tenant-scoped requests."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import func, select

from vepna.auth import (
    AuthenticatedPrincipal,
    SessionPrincipal,
    csrf_cookie_name,
    hash_session_token,
    organization_cookie_name,
    platform_user_cookie_name,
    session_cookie_name,
    session_is_expired,
)
from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import AuthenticationError, CsrfError
from vepna.models import AuditLog, AuthSession, Membership, Organization, PlatformAuditEvent, User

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


async def _get_tenant_principal(
    request: Request, token_hash: bytes, selected_organization_id: UUID
) -> SessionPrincipal:
    """Resolve the opaque cookie and membership in one transaction.

    The organization selector cookie sets the RLS context before the session
    lookup. Authentication succeeds only when the opaque token belongs to the
    same organization, so the selector is never trusted as identity.
    """
    settings = get_settings()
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
            platform_operator = bool(
                await session.scalar(select(func.vepna_is_platform_operator(auth_session.user_id)))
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
                    organization_id=selected_organization_id,
                    role=membership.role,
                    expires_at=auth_session.expires_at,
                    platform_operator=platform_operator,
                )

    if reject_after_commit or principal is None:
        raise AuthenticationError()
    request.state.security_principal = principal
    return principal


async def _get_platform_only_principal(
    request: Request, token_hash: bytes, selected_user_id: UUID
) -> AuthenticatedPrincipal:
    settings = get_settings()
    now = datetime.now(UTC)
    principal: AuthenticatedPrincipal | None = None
    reject_after_commit = False
    async with db_session(platform_operator_id=selected_user_id) as session:
        auth_session = await session.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_hash,
                AuthSession.user_id == selected_user_id,
                AuthSession.organization_id.is_(None),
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
                PlatformAuditEvent(
                    actor_user_id=selected_user_id,
                    action="auth.platform_session_expired",
                    target_type="session",
                    target_id=str(auth_session.id),
                    success=False,
                    event_metadata={},
                )
            )
            reject_after_commit = True
        else:
            _validate_session_csrf(request, auth_session)
            user = await session.scalar(
                select(User).where(
                    User.id == selected_user_id,
                    User.is_active.is_(True),
                    func.vepna_account_is_allowed(User.id),
                    func.vepna_is_platform_operator(User.id),
                )
            )
            if user is None:
                auth_session.revoked_at = now
                reject_after_commit = True
            else:
                if now - auth_session.last_seen_at >= timedelta(
                    seconds=settings.session_touch_interval_seconds
                ):
                    auth_session.last_seen_at = now
                principal = AuthenticatedPrincipal(
                    session_id=auth_session.id,
                    user_id=user.id,
                    organization_id=None,
                    role=None,
                    expires_at=auth_session.expires_at,
                    platform_operator=True,
                )
    if reject_after_commit or principal is None:
        raise AuthenticationError()
    request.state.security_principal = principal
    return principal


async def get_authenticated_principal(
    request: Request,
) -> AuthenticatedPrincipal | SessionPrincipal:
    """Resolve either a tenant session or a membership-free platform session.

    Both selector cookies are untrusted lookup hints. A forged value cannot
    create identity because the opaque token, RLS context and server-side grant
    must all agree.
    """
    settings = get_settings()
    token_hash = hash_session_token(request.cookies.get(session_cookie_name(settings), ""))
    if not token_hash:
        raise AuthenticationError()
    try:
        organization_id = UUID(request.cookies.get(organization_cookie_name(settings), ""))
    except (ValueError, AttributeError):
        organization_id = None
    if organization_id is not None:
        return await _get_tenant_principal(request, token_hash, organization_id)
    try:
        platform_user_id = UUID(request.cookies.get(platform_user_cookie_name(settings), ""))
    except (ValueError, AttributeError):
        platform_user_id = None
    if platform_user_id is None:
        raise AuthenticationError()
    return await _get_platform_only_principal(request, token_hash, platform_user_id)


CurrentAuthenticatedPrincipal = Annotated[
    AuthenticatedPrincipal | SessionPrincipal, Depends(get_authenticated_principal)
]


async def get_current_principal(request: Request) -> SessionPrincipal:
    principal = await get_authenticated_principal(request)
    if not isinstance(principal, SessionPrincipal):
        raise AuthenticationError()
    return principal


CurrentPrincipal = Annotated[SessionPrincipal, Depends(get_current_principal)]
