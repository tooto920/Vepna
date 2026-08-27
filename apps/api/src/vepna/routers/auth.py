"""Authentication endpoints backed by Argon2id and opaque sessions."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from vepna.auth import (
    hash_session_token,
    new_session_token,
    normalize_email,
    reject_authentication,
    session_cookie_name,
    session_expiry,
    verify_password,
)
from vepna.auth_deps import CurrentPrincipal
from vepna.config import get_settings
from vepna.db import db_session
from vepna.models import AuditLog, AuthSession, Membership, Organization, User
from vepna.rate_limit import enforce_login_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    organization_slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$")

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        try:
            return normalize_email(value)
        except ValueError as exc:
            raise ValueError("email must be a valid address") from exc


class ActorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    organization_id: str
    role: str
    expires_at: datetime | None = None


@router.post("/login", response_model=ActorResponse)
async def login(payload: LoginRequest, request: Request, response: Response) -> ActorResponse:
    """Authenticate within an explicitly named organization.

    Requiring the slug before touching memberships allows membership RLS to be
    active even during login. All failure branches return the same message.
    """
    settings = get_settings()
    await enforce_login_rate_limit(request, payload.email)
    async with db_session() as session:
        organization = await session.scalar(
            select(Organization).where(
                Organization.slug == payload.organization_slug,
                Organization.status == "ACTIVE",
            )
        )
    if organization is None:
        raise reject_authentication()

    failed = False
    raw_token = ""
    expires_at = session_expiry(settings)
    user: User | None = None
    membership: Membership | None = None
    async with db_session(organization.id) as session:
        row = (
            await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    User.email == payload.email,
                    User.is_active.is_(True),
                    Membership.organization_id == organization.id,
                    Membership.is_active.is_(True),
                )
            )
        ).one_or_none()
        if row is None:
            failed = True
            session.add(
                AuditLog(
                    organization_id=organization.id,
                    action="auth.login_failed",
                    resource_type="auth",
                    event_metadata={"method": "password"},
                )
            )
        else:
            candidate_user, candidate_membership = row
            if not verify_password(candidate_user.password_hash, payload.password):
                failed = True
                session.add(
                    AuditLog(
                        organization_id=organization.id,
                        action="auth.login_failed",
                        resource_type="auth",
                        event_metadata={"method": "password"},
                    )
                )
            else:
                user, membership = candidate_user, candidate_membership
                raw_token = new_session_token()
                expires_at = session_expiry(settings)
                auth_session = AuthSession(
                    organization_id=organization.id,
                    user_id=candidate_user.id,
                    token_hash=hash_session_token(raw_token),
                    expires_at=expires_at,
                    user_agent=(request.headers.get("user-agent") or "")[:512] or None,
                )
                session.add(auth_session)
                await session.flush()
                session.add(
                    AuditLog(
                        organization_id=organization.id,
                        actor_user_id=candidate_user.id,
                        action="auth.login",
                        resource_type="session",
                        resource_id=str(auth_session.id),
                        event_metadata={"method": "password"},
                    )
                )

    if failed:
        raise reject_authentication()
    assert user is not None and membership is not None

    response.set_cookie(
        key=session_cookie_name(settings),
        value=raw_token,
        max_age=settings.session_ttl_hours * 60 * 60,
        expires=expires_at,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
    return ActorResponse(
        user_id=str(user.id),
        organization_id=str(organization.id),
        role=membership.role,
        expires_at=expires_at,
    )


@router.get("/me", response_model=ActorResponse)
async def me(principal: CurrentPrincipal) -> ActorResponse:
    return ActorResponse(
        user_id=str(principal.user_id),
        organization_id=str(principal.organization_id),
        role=principal.role,
        expires_at=principal.expires_at,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(principal: CurrentPrincipal, response: Response) -> Response:
    settings = get_settings()
    now = datetime.now(UTC)
    async with db_session(principal.organization_id) as session:
        auth_session = await session.scalar(
            select(AuthSession).where(AuthSession.id == principal.session_id)
        )
        if auth_session is not None and auth_session.revoked_at is None:
            auth_session.revoked_at = now
            session.add(
                AuditLog(
                    organization_id=principal.organization_id,
                    actor_user_id=principal.user_id,
                    action="auth.logout",
                    resource_type="session",
                    resource_id=str(principal.session_id),
                    event_metadata={"method": "password"},
                )
            )
    response.delete_cookie(key=session_cookie_name(settings), path="/")
    return response
