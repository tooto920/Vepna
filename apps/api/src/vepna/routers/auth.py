"""Authentication endpoints backed by Argon2id and opaque sessions."""

import hashlib
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from vepna.account_security import (
    deliver_security_notice,
    privacy_hash,
    process_password_reset_request,
)
from vepna.auth import (
    AuthenticatedPrincipal,
    SessionPrincipal,
    csrf_cookie_name,
    hash_password,
    hash_session_token,
    new_csrf_token,
    new_session_token,
    normalize_email,
    organization_cookie_name,
    platform_user_cookie_name,
    reject_authentication,
    session_cookie_name,
    session_expiry,
    session_is_expired,
    verify_password,
)
from vepna.auth_deps import CurrentAuthenticatedPrincipal
from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import (
    ActivationError,
    ConflictError,
    NotFoundError,
    PasswordResetError,
    PasswordResetRequiredError,
)
from vepna.logging import get_logger
from vepna.models import (
    AuditLog,
    AuthSession,
    MemberActivationToken,
    Membership,
    Organization,
    PlatformAuditEvent,
    User,
)
from vepna.rate_limit import enforce_login_rate_limit, enforce_sensitive_action_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger(__name__)
_DUMMY_PASSWORD_HASH = hash_password("vepna-timing-equalization-not-a-credential")


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _log_login_failure(payload: "LoginRequest") -> None:
    logger.warning(
        "auth_login_failed",
        account_hash=_fingerprint(payload.email),
        organization_hash=_fingerprint(payload.organization_slug or "platform"),
    )


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=session_cookie_name(settings),
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key=csrf_cookie_name(settings),
        path="/",
        secure=settings.is_production,
        httponly=False,
        samesite="strict",
    )
    response.delete_cookie(
        key=organization_cookie_name(settings),
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key=platform_user_cookie_name(settings),
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    organization_slug: str | None = Field(
        default=None, min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$"
    )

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
    organization_id: str | None
    role: str | None
    platform_operator: bool = False
    expires_at: datetime | None = None


class SessionResponse(BaseModel):
    id: UUID
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    current: bool
    user_agent: str | None


class ActivateMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$")
    token: str = Field(min_length=32, max_length=512)
    password: str = Field(min_length=12, max_length=128)


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        try:
            return normalize_email(value)
        except ValueError as exc:
            raise ValueError("email must be a valid address") from exc


class PasswordResetRequestResponse(BaseModel):
    message: str


class CompletePasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$")
    token: str = Field(min_length=32, max_length=512)
    password: str = Field(min_length=12, max_length=128)


class CompletePasswordResetResponse(BaseModel):
    revoked_count: int


class AccountResponse(BaseModel):
    user_id: UUID
    email: str
    display_name: str
    role: str | None


class UpdateProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(min_length=1, max_length=160)

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("display name must not be blank")
        return normalized


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=128)


class SessionActionResponse(BaseModel):
    revoked_count: int


IdentityPrincipal = AuthenticatedPrincipal | SessionPrincipal


def _add_identity_audit(
    session: AsyncSession,
    principal: IdentityPrincipal,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict[str, object] | None = None,
    success: bool = True,
) -> None:
    if principal.organization_id is None:
        session.add(
            PlatformAuditEvent(
                actor_user_id=principal.user_id,
                action=action,
                target_type=resource_type,
                target_id=resource_id,
                success=success,
                event_metadata=metadata or {},
            )
        )
    else:
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                event_metadata=metadata or {},
            )
        )


@router.post("/login", response_model=ActorResponse)
async def login(payload: LoginRequest, request: Request, response: Response) -> ActorResponse:
    """Authenticate to a tenant, or to a dedicated membership-free operator session."""
    settings = get_settings()
    await enforce_login_rate_limit(request, payload.email)
    if payload.organization_slug is None:
        return await _login_platform_operator(payload, request, response)

    async with db_session() as session:
        organization = await session.scalar(
            select(Organization).where(
                Organization.slug == payload.organization_slug,
                Organization.status == "ACTIVE",
            )
        )
    if organization is None:
        verify_password(_DUMMY_PASSWORD_HASH, payload.password)
        _log_login_failure(payload)
        raise reject_authentication()

    failed = False
    password_reset_required = False
    raw_token: str | None = None
    expires_at = session_expiry(settings)
    user: User | None = None
    membership: Membership | None = None
    csrf_token = new_csrf_token()
    async with db_session(organization.id) as session:
        row = (
            await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    User.email == payload.email,
                    User.is_active.is_(True),
                    func.vepna_account_is_allowed(User.id),
                    Membership.organization_id == organization.id,
                    Membership.is_active.is_(True),
                )
            )
        ).one_or_none()
        if row is None:
            verify_password(_DUMMY_PASSWORD_HASH, payload.password)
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
            elif candidate_user.must_change_password:
                password_reset_required = True
                session.add(
                    AuditLog(
                        organization_id=organization.id,
                        actor_user_id=candidate_user.id,
                        action="auth.login_password_reset_required",
                        resource_type="user",
                        resource_id=str(candidate_user.id),
                        event_metadata={},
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
                    csrf_token_hash=hash_session_token(csrf_token),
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
        _log_login_failure(payload)
        raise reject_authentication()
    if password_reset_required:
        _clear_auth_cookies(response)
        _set_no_store(response)
        raise PasswordResetRequiredError()
    if user is None or membership is None or raw_token is None:
        logger.error("auth_login_invariant_failed")
        raise reject_authentication()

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
    response.set_cookie(
        key=csrf_cookie_name(settings),
        value=csrf_token,
        max_age=settings.session_ttl_hours * 60 * 60,
        expires=expires_at,
        httponly=False,
        secure=settings.is_production,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key=organization_cookie_name(settings),
        value=str(organization.id),
        max_age=settings.session_ttl_hours * 60 * 60,
        expires=expires_at,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
    response.delete_cookie(
        key=platform_user_cookie_name(settings),
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )
    async with db_session() as session:
        is_platform_operator = bool(
            await session.scalar(select(func.vepna_is_platform_operator(user.id)))
        )
    _set_no_store(response)
    return ActorResponse(
        user_id=str(user.id),
        organization_id=str(organization.id),
        role=membership.role,
        expires_at=expires_at,
        platform_operator=is_platform_operator,
    )


async def _login_platform_operator(
    payload: LoginRequest, request: Request, response: Response
) -> ActorResponse:
    """Create a session with no school membership or tenant privileges."""
    settings = get_settings()
    async with db_session() as session:
        user = await session.scalar(
            select(User).where(
                User.email == payload.email,
                User.is_active.is_(True),
                User.must_change_password.is_(False),
                func.vepna_account_is_allowed(User.id),
                func.vepna_is_platform_operator(User.id),
            )
        )
    if user is None:
        verify_password(_DUMMY_PASSWORD_HASH, payload.password)
        _log_login_failure(payload)
        raise reject_authentication()
    if not verify_password(user.password_hash, payload.password):
        async with db_session(platform_operator_id=user.id) as session:
            session.add(
                PlatformAuditEvent(
                    actor_user_id=user.id,
                    action="auth.platform_login_failed",
                    target_type="auth",
                    success=False,
                    event_metadata={"method": "password"},
                )
            )
        _log_login_failure(payload)
        raise reject_authentication()

    raw_token = new_session_token()
    csrf_token = new_csrf_token()
    expires_at = session_expiry(settings)
    async with db_session(platform_operator_id=user.id) as session:
        auth_session = AuthSession(
            organization_id=None,
            user_id=user.id,
            token_hash=hash_session_token(raw_token),
            csrf_token_hash=hash_session_token(csrf_token),
            expires_at=expires_at,
            user_agent=(request.headers.get("user-agent") or "")[:512] or None,
        )
        session.add(auth_session)
        await session.flush()
        session.add(
            PlatformAuditEvent(
                actor_user_id=user.id,
                action="auth.platform_login",
                target_type="session",
                target_id=str(auth_session.id),
                success=True,
                event_metadata={"method": "password"},
            )
        )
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
    response.set_cookie(
        key=csrf_cookie_name(settings),
        value=csrf_token,
        max_age=settings.session_ttl_hours * 60 * 60,
        expires=expires_at,
        httponly=False,
        secure=settings.is_production,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        key=platform_user_cookie_name(settings),
        value=str(user.id),
        max_age=settings.session_ttl_hours * 60 * 60,
        expires=expires_at,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )
    response.delete_cookie(
        key=organization_cookie_name(settings),
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )
    _set_no_store(response)
    return ActorResponse(
        user_id=str(user.id),
        organization_id=None,
        role=None,
        expires_at=expires_at,
        platform_operator=True,
    )


@router.post("/activate", status_code=status.HTTP_204_NO_CONTENT)
async def activate_member(
    payload: ActivateMemberRequest, request: Request, response: Response
) -> Response:
    """Consume a short-lived one-time token without revealing its state."""
    await enforce_sensitive_action_rate_limit(request, scope="activation", subject=payload.token)
    async with db_session() as session:
        organization = await session.scalar(
            select(Organization).where(
                Organization.slug == payload.organization_slug,
                Organization.status == "ACTIVE",
            )
        )
    if organization is None:
        verify_password(_DUMMY_PASSWORD_HASH, payload.password)
        raise ActivationError()

    now = datetime.now(UTC)
    failed = False
    async with db_session(organization.id) as session:
        activation = await session.scalar(
            select(MemberActivationToken).where(
                MemberActivationToken.organization_id == organization.id,
                MemberActivationToken.token_hash == hash_session_token(payload.token),
            )
        )
        if (
            activation is None
            or activation.used_at is not None
            or activation.revoked_at is not None
            or activation.expires_at <= now
        ):
            verify_password(_DUMMY_PASSWORD_HASH, payload.password)
            failed = True
            if activation is not None:
                session.add(
                    AuditLog(
                        organization_id=organization.id,
                        action="member.activation_failed",
                        resource_type="membership",
                        resource_id=str(activation.user_id),
                        event_metadata={"reason": "invalid_or_expired"},
                    )
                )
        else:
            row = (
                await session.execute(
                    select(User, Membership)
                    .join(Membership, Membership.user_id == User.id)
                    .where(
                        User.id == activation.user_id,
                        Membership.organization_id == organization.id,
                        Membership.user_id == activation.user_id,
                        Membership.is_active.is_(True),
                        Membership.activated_at.is_(None),
                    )
                )
            ).one_or_none()
            if row is None:
                failed = True
            else:
                user, membership = row
                user.password_hash = hash_password(payload.password)
                user.is_active = True
                user.deactivated_at = None
                user.must_change_password = False
                membership.activated_at = now
                activation.used_at = now
                session.add(
                    AuditLog(
                        organization_id=organization.id,
                        actor_user_id=user.id,
                        action="member.activated",
                        resource_type="membership",
                        resource_id=str(user.id),
                        event_metadata={},
                    )
                )
    if failed:
        raise ActivationError()
    _set_no_store(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post(
    "/password-reset/request",
    response_model=PasswordResetRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    response: Response,
) -> PasswordResetRequestResponse:
    """Accept every well-formed request without exposing account existence."""
    await enforce_sensitive_action_rate_limit(
        request, scope="password-reset-request", subject=privacy_hash(payload.email)
    )
    background_tasks.add_task(process_password_reset_request, email=payload.email)
    _set_no_store(response)
    return PasswordResetRequestResponse(
        message="Pokud způsobilý účet existuje, poslali jsme pokyny pro změnu hesla."
    )


@router.post("/password-reset/complete", response_model=CompletePasswordResetResponse)
async def complete_password_reset(
    payload: CompletePasswordResetRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    response: Response,
) -> CompletePasswordResetResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="password-reset-complete", subject=privacy_hash(payload.token)
    )
    async with db_session() as session:
        organization = await session.scalar(
            select(Organization).where(
                Organization.slug == payload.organization_slug,
                Organization.status == "ACTIVE",
            )
        )
    if organization is None:
        hash_password(payload.password)
        raise PasswordResetError()

    row = None
    async with db_session(organization.id) as session:
        result = await session.execute(
            text(
                "SELECT user_id, organization_id, revoked_count "
                "FROM vepna_complete_password_reset("
                ":organization_id, :token_hash, :password_hash, :now)"
            ),
            {
                "organization_id": organization.id,
                "token_hash": bytes.fromhex(privacy_hash(payload.token)),
                "password_hash": hash_password(payload.password),
                "now": datetime.now(UTC),
            },
        )
        row = result.mappings().one_or_none()
        if row is not None:
            session.add(
                AuditLog(
                    organization_id=organization.id,
                    actor_user_id=row["user_id"],
                    action="account.password_reset_completed",
                    resource_type="user",
                    resource_id=str(row["user_id"]),
                    event_metadata={"sessions_revoked": row["revoked_count"]},
                )
            )
            user = await session.scalar(select(User).where(User.id == row["user_id"]))
            if user is not None:
                background_tasks.add_task(
                    deliver_security_notice,
                    recipient=user.email,
                    heading="Heslo bylo změněno",
                    body=(
                        "Heslo k vašemu účtu bylo obnoveno a předchozí relace byly ukončeny. "
                        "Pokud jste změnu neprovedli, kontaktujte správce školy."
                    ),
                )
    if row is None:
        raise PasswordResetError()
    _clear_auth_cookies(response)
    _set_no_store(response)
    return CompletePasswordResetResponse(revoked_count=int(row["revoked_count"]))


@router.get("/me", response_model=ActorResponse)
async def me(principal: CurrentAuthenticatedPrincipal, response: Response) -> ActorResponse:
    _set_no_store(response)
    return ActorResponse(
        user_id=str(principal.user_id),
        organization_id=(str(principal.organization_id) if principal.organization_id else None),
        role=principal.role,
        expires_at=principal.expires_at,
        platform_operator=principal.platform_operator,
    )


@router.get("/account", response_model=AccountResponse)
async def account(principal: CurrentAuthenticatedPrincipal, response: Response) -> AccountResponse:
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        user = await session.scalar(select(User).where(User.id == principal.user_id))
    if user is None:
        raise NotFoundError()
    _set_no_store(response)
    return AccountResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=principal.role,
    )


@router.patch("/account", response_model=AccountResponse)
async def update_account(
    payload: UpdateProfileRequest,
    principal: CurrentAuthenticatedPrincipal,
    response: Response,
) -> AccountResponse:
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        user = await session.scalar(select(User).where(User.id == principal.user_id))
        if user is None:
            raise NotFoundError()
        user.display_name = payload.display_name
        _add_identity_audit(
            session,
            principal,
            action="account.profile_updated",
            resource_type="user",
            resource_id=str(user.id),
            metadata={"fields": ["display_name"]},
        )
    _set_no_store(response)
    return AccountResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=principal.role,
    )


@router.post("/password", response_model=SessionActionResponse)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    principal: CurrentAuthenticatedPrincipal,
    background_tasks: BackgroundTasks,
) -> SessionActionResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="password", subject=str(principal.user_id)
    )
    now = datetime.now(UTC)
    failed = False
    revoked_count = 0
    recipient: str | None = None
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        user = await session.scalar(select(User).where(User.id == principal.user_id))
        if user is None or not verify_password(user.password_hash, payload.current_password):
            failed = True
            _add_identity_audit(
                session,
                principal,
                action="account.password_change_failed",
                resource_type="user",
                resource_id=str(principal.user_id),
                success=False,
            )
        elif verify_password(user.password_hash, payload.new_password):
            raise ConflictError("Nové heslo musí být odlišné od současného.")
        else:
            user.password_hash = hash_password(payload.new_password)
            user.must_change_password = False
            recipient = user.email
            revoked_count = int(
                await session.scalar(
                    select(
                        func.vepna_revoke_user_sessions(
                            principal.user_id, principal.session_id, now
                        )
                    )
                )
                or 0
            )
            current_session = await session.scalar(
                select(AuthSession).where(AuthSession.id == principal.session_id)
            )
            if current_session is not None:
                current_session.platform_primary_verified_until = None
                current_session.platform_elevated_until = None
                current_session.platform_credential_id = None
            _add_identity_audit(
                session,
                principal,
                action="account.password_changed",
                resource_type="user",
                resource_id=str(principal.user_id),
                metadata={"other_sessions_revoked": revoked_count},
            )
    if failed:
        raise reject_authentication()
    if recipient is not None:
        background_tasks.add_task(
            deliver_security_notice,
            recipient=recipient,
            heading="Heslo bylo změněno",
            body=(
                "Heslo k vašemu účtu bylo změněno a ostatní relace byly ukončeny. "
                "Pokud jste změnu neprovedli, kontaktujte správce školy."
            ),
        )
    return SessionActionResponse(revoked_count=revoked_count)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(principal: CurrentAuthenticatedPrincipal, response: Response) -> Response:
    now = datetime.now(UTC)
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        auth_session = await session.scalar(
            select(AuthSession).where(AuthSession.id == principal.session_id)
        )
        if auth_session is not None and auth_session.revoked_at is None:
            auth_session.revoked_at = now
            if principal.organization_id is None:
                session.add(
                    PlatformAuditEvent(
                        actor_user_id=principal.user_id,
                        action="auth.platform_logout",
                        target_type="session",
                        target_id=str(principal.session_id),
                        success=True,
                        event_metadata={"reason": "user_logout"},
                    )
                )
            else:
                session.add(
                    AuditLog(
                        organization_id=principal.organization_id,
                        actor_user_id=principal.user_id,
                        action="auth.logout",
                        resource_type="session",
                        resource_id=str(principal.session_id),
                        event_metadata={"reason": "user_logout"},
                    )
                )
    _clear_auth_cookies(response)
    _set_no_store(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(
    principal: CurrentAuthenticatedPrincipal,
    response: Response,
) -> list[SessionResponse]:
    """List only the caller's active, non-expired sessions."""
    settings = get_settings()
    now = datetime.now(UTC)
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        sessions = (
            await session.scalars(
                select(AuthSession)
                .where(
                    AuthSession.organization_id == principal.organization_id,
                    AuthSession.user_id == principal.user_id,
                    AuthSession.revoked_at.is_(None),
                    AuthSession.expires_at > now,
                )
                .order_by(AuthSession.created_at.desc(), AuthSession.id)
            )
        ).all()
    _set_no_store(response)
    return [
        SessionResponse(
            id=item.id,
            created_at=item.created_at,
            last_seen_at=item.last_seen_at,
            expires_at=item.expires_at,
            current=item.id == principal.session_id,
            user_agent=item.user_agent,
        )
        for item in sessions
        if not session_is_expired(
            settings,
            expires_at=item.expires_at,
            last_seen_at=item.last_seen_at,
            now=now,
        )
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: UUID,
    principal: CurrentAuthenticatedPrincipal,
    response: Response,
) -> Response:
    """Revoke one of the caller's sessions without exposing other users' IDs."""
    now = datetime.now(UTC)
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        target = await session.scalar(
            select(AuthSession).where(
                AuthSession.id == session_id,
                AuthSession.organization_id == principal.organization_id,
                AuthSession.user_id == principal.user_id,
                AuthSession.revoked_at.is_(None),
            )
        )
        if target is None:
            raise NotFoundError()
        target.revoked_at = now
        _add_identity_audit(
            session,
            principal,
            action="auth.session_revoked",
            resource_type="session",
            resource_id=str(target.id),
            metadata={"reason": "user_revocation"},
        )
    if session_id == principal.session_id:
        _clear_auth_cookies(response)
    _set_no_store(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/sessions/actions/revoke-others", response_model=SessionActionResponse)
async def revoke_other_sessions(
    principal: CurrentAuthenticatedPrincipal,
) -> SessionActionResponse:
    now = datetime.now(UTC)
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        result = await session.execute(
            update(AuthSession)
            .where(
                AuthSession.organization_id == principal.organization_id,
                AuthSession.user_id == principal.user_id,
                AuthSession.id != principal.session_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        count = int(result.rowcount or 0)
        _add_identity_audit(
            session,
            principal,
            action="auth.other_sessions_revoked",
            resource_type="session",
            metadata={"sessions_revoked": count},
        )
    return SessionActionResponse(revoked_count=count)


@router.post("/sessions/actions/revoke-all", response_model=SessionActionResponse)
async def revoke_all_sessions(
    principal: CurrentAuthenticatedPrincipal, response: Response
) -> SessionActionResponse:
    now = datetime.now(UTC)
    async with db_session(
        principal.organization_id,
        platform_operator_id=(principal.user_id if principal.organization_id is None else None),
    ) as session:
        result = await session.execute(
            update(AuthSession)
            .where(
                AuthSession.organization_id == principal.organization_id,
                AuthSession.user_id == principal.user_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        count = int(result.rowcount or 0)
        _add_identity_audit(
            session,
            principal,
            action="auth.all_sessions_revoked",
            resource_type="session",
            metadata={"sessions_revoked": count},
        )
    _clear_auth_cookies(response)
    _set_no_store(response)
    return SessionActionResponse(revoked_count=count)
