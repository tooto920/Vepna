"""WebAuthn possession proof and credential lifecycle for Operations HQ."""

import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, options_to_json_dict
from webauthn.helpers.exceptions import InvalidAuthenticationResponse, InvalidRegistrationResponse
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import AuthenticationError, ConflictError, ForbiddenError, NotFoundError
from vepna.models import (
    AuthSession,
    PlatformAuditEvent,
    PlatformCredential,
    PlatformMfaFactor,
    PlatformOperator,
    PlatformWebauthnChallenge,
    User,
)
from vepna.platform_auth import (
    CurrentPlatformPrincipal,
    CurrentPlatformVaultPrincipal,
    PlatformPrincipal,
    elevation_is_active,
)
from vepna.rate_limit import enforce_sensitive_action_rate_limit

router = APIRouter(prefix="/platform", tags=["platform-webauthn"])

_MAX_CREDENTIAL_PAYLOAD_BYTES = 128 * 1024
_ALLOWED_TRANSPORTS = {"ble", "cable", "hybrid", "internal", "nfc", "smart-card", "usb"}


def _validate_credential_payload(value: dict[str, Any]) -> dict[str, Any]:
    try:
        encoded_size = len(json.dumps(value, separators=(",", ":")).encode("utf-8"))
    except (TypeError, ValueError) as error:
        raise ValueError("Neplatný formát WebAuthn credentialu.") from error
    if encoded_size > _MAX_CREDENTIAL_PAYLOAD_BYTES:
        raise ValueError("WebAuthn credential je příliš velký.")
    if not isinstance(value.get("id"), str) or not isinstance(value.get("response"), dict):
        raise ValueError("Neplatný formát WebAuthn credentialu.")
    return value


def _safe_transports(credential: dict[str, Any]) -> list[str]:
    raw = credential.get("response", {}).get("transports", [])
    if not isinstance(raw, list):
        return []
    return list(dict.fromkeys(item for item in raw if item in _ALLOWED_TRANSPORTS))[:8]


class WebauthnOptionsResponse(BaseModel):
    options: dict[str, Any]


class RegistrationVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    credential: dict[str, Any]

    _credential_is_bounded = field_validator("credential")(_validate_credential_payload)


class AuthenticationVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: dict[str, Any]

    _credential_is_bounded = field_validator("credential")(_validate_credential_payload)


class CredentialRenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)


class CredentialResponse(BaseModel):
    id: UUID
    name: str
    device_type: str
    backed_up: bool
    transports: list[str]
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    current: bool


class CredentialActionResponse(BaseModel):
    affected_count: int


def _clean_name(value: str) -> str:
    name = " ".join(value.split())
    if not name:
        raise ConflictError("Název zařízení nesmí být prázdný.")
    return name


def _primary_is_active(auth_session: AuthSession) -> bool:
    return elevation_is_active(auth_session.platform_primary_verified_until)


async def _audit(
    session: AsyncSession,
    *,
    actor_user_id: UUID,
    action: str,
    target_id: str | None = None,
    success: bool = True,
    metadata: dict[str, Any] | None = None,
) -> None:
    session.add(
        PlatformAuditEvent(
            actor_user_id=actor_user_id,
            action=action,
            target_type="platform_credential",
            target_id=target_id,
            success=success,
            event_metadata=metadata or {},
        )
    )


async def _replace_challenge(
    session: AsyncSession, *, user_id: UUID, session_id: UUID, purpose: str
) -> bytes:
    now = datetime.now(UTC)
    await session.execute(
        update(PlatformWebauthnChallenge)
        .where(
            PlatformWebauthnChallenge.session_id == session_id,
            PlatformWebauthnChallenge.purpose == purpose,
            PlatformWebauthnChallenge.used_at.is_(None),
        )
        .values(used_at=now)
    )
    challenge = secrets.token_bytes(32)
    session.add(
        PlatformWebauthnChallenge(
            user_id=user_id,
            session_id=session_id,
            purpose=purpose,
            challenge=challenge,
            expires_at=now
            + timedelta(minutes=get_settings().platform_webauthn_challenge_ttl_minutes),
        )
    )
    return challenge


async def _consume_challenge(
    session: AsyncSession, *, principal: PlatformPrincipal, purpose: str
) -> PlatformWebauthnChallenge | None:
    now = datetime.now(UTC)
    challenge = await session.scalar(
        select(PlatformWebauthnChallenge)
        .where(
            PlatformWebauthnChallenge.user_id == principal.user_id,
            PlatformWebauthnChallenge.session_id == principal.session_id,
            PlatformWebauthnChallenge.purpose == purpose,
            PlatformWebauthnChallenge.used_at.is_(None),
        )
        .order_by(PlatformWebauthnChallenge.created_at.desc())
        .with_for_update()
    )
    if challenge is not None:
        challenge.used_at = now
    if challenge is None or challenge.expires_at <= now:
        return None
    return challenge


async def _registration_allowed(
    session: AsyncSession, principal: PlatformPrincipal
) -> tuple[AuthSession, PlatformOperator, int]:
    auth_session = await session.scalar(
        select(AuthSession).where(AuthSession.id == principal.session_id).with_for_update()
    )
    operator = await session.scalar(
        select(PlatformOperator)
        .where(PlatformOperator.user_id == principal.user_id)
        .with_for_update()
    )
    factor = await session.scalar(
        select(PlatformMfaFactor).where(
            PlatformMfaFactor.user_id == principal.user_id,
            PlatformMfaFactor.enabled_at.is_not(None),
        )
    )
    active_count = int(
        await session.scalar(
            select(func.count(PlatformCredential.id)).where(
                PlatformCredential.user_id == principal.user_id,
                PlatformCredential.revoked_at.is_(None),
            )
        )
        or 0
    )
    if (
        auth_session is None
        or operator is None
        or factor is None
        or not _primary_is_active(auth_session)
    ):
        raise ForbiddenError("Nejprve potvrďte heslo a platformové MFA.")
    existing_vault = (
        elevation_is_active(auth_session.platform_elevated_until)
        and auth_session.platform_credential_id is not None
        and await session.scalar(
            select(PlatformCredential.id).where(
                PlatformCredential.id == auth_session.platform_credential_id,
                PlatformCredential.user_id == principal.user_id,
                PlatformCredential.revoked_at.is_(None),
            )
        )
        is not None
    )
    if active_count == 0:
        if not operator.bootstrap_allowed or operator.bootstrap_completed_at is not None:
            raise ForbiddenError("První zařízení musí autorizovat správce mimo webovou aplikaci.")
    elif not existing_vault:
        raise ForbiddenError("Další zařízení vyžaduje ověření existujícím passkey.")
    return auth_session, operator, active_count


@router.post("/credentials/registration/options", response_model=WebauthnOptionsResponse)
async def registration_options(
    request: Request, principal: CurrentPlatformPrincipal, response: Response
) -> WebauthnOptionsResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="platform-webauthn-registration", subject=str(principal.user_id)
    )
    settings = get_settings()
    async with db_session(platform_operator_id=principal.user_id) as session:
        _, _, _ = await _registration_allowed(session, principal)
        user = await session.scalar(select(User).where(User.id == principal.user_id))
        credentials = (
            await session.scalars(
                select(PlatformCredential).where(
                    PlatformCredential.user_id == principal.user_id,
                    PlatformCredential.revoked_at.is_(None),
                )
            )
        ).all()
        if user is None:
            raise NotFoundError()
        challenge = await _replace_challenge(
            session,
            user_id=principal.user_id,
            session_id=principal.session_id,
            purpose="REGISTRATION",
        )
        await _audit(
            session,
            actor_user_id=principal.user_id,
            action="platform.credential_enrollment_started",
        )
        options = generate_registration_options(
            rp_id=settings.platform_webauthn_rp_id,
            rp_name=settings.platform_webauthn_rp_name,
            user_name=user.email,
            user_id=principal.user_id.bytes,
            user_display_name=user.display_name,
            challenge=challenge,
            timeout=settings.platform_webauthn_challenge_ttl_minutes * 60_000,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.PREFERRED,
                user_verification=UserVerificationRequirement.REQUIRED,
            ),
            exclude_credentials=[
                PublicKeyCredentialDescriptor(id=item.credential_id) for item in credentials
            ],
        )
    response.headers["Cache-Control"] = "no-store"
    return WebauthnOptionsResponse(options=options_to_json_dict(options))


@router.post("/credentials/registration/verify", response_model=CredentialResponse)
async def verify_registration(
    payload: RegistrationVerifyRequest,
    request: Request,
    principal: CurrentPlatformPrincipal,
    response: Response,
) -> CredentialResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="platform-webauthn-registration", subject=str(principal.user_id)
    )
    settings = get_settings()
    now = datetime.now(UTC)
    created: PlatformCredential | None = None
    failed = False
    async with db_session(platform_operator_id=principal.user_id) as session:
        auth_session, operator, active_count = await _registration_allowed(session, principal)
        challenge = await _consume_challenge(session, principal=principal, purpose="REGISTRATION")
        try:
            if challenge is None:
                raise InvalidRegistrationResponse("challenge unavailable")
            verified = verify_registration_response(
                credential=payload.credential,
                expected_challenge=challenge.challenge,
                expected_rp_id=settings.platform_webauthn_rp_id,
                expected_origin=settings.platform_webauthn_origins,
                require_user_verification=True,
            )
            duplicate = await session.scalar(
                select(PlatformCredential.id).where(
                    PlatformCredential.credential_id == verified.credential_id
                )
            )
            if duplicate is not None:
                raise InvalidRegistrationResponse("credential already registered")
            created = PlatformCredential(
                user_id=principal.user_id,
                credential_id=verified.credential_id,
                public_key=verified.credential_public_key,
                sign_count=verified.sign_count,
                transports=_safe_transports(payload.credential),
                device_type=verified.credential_device_type.value,
                backed_up=verified.credential_backed_up,
                name=_clean_name(payload.name),
                last_used_at=now,
            )
            session.add(created)
            await session.flush()
            auth_session.platform_credential_id = created.id
            auth_session.platform_elevated_until = now + timedelta(
                minutes=settings.platform_elevation_minutes
            )
            if active_count == 0:
                operator.bootstrap_allowed = False
                operator.bootstrap_completed_at = now
            await _audit(
                session,
                actor_user_id=principal.user_id,
                action="platform.credential_created",
                target_id=str(created.id),
                metadata={"bootstrap": active_count == 0},
            )
            if active_count == 0:
                await _audit(
                    session,
                    actor_user_id=principal.user_id,
                    action="platform.bootstrap_completed",
                    target_id=str(created.id),
                )
        except (InvalidRegistrationResponse, ValueError, KeyError, TypeError):
            failed = True
            await _audit(
                session,
                actor_user_id=principal.user_id,
                action="platform.credential_registration_failed",
                success=False,
            )
    if failed or created is None:
        raise AuthenticationError("Registraci passkey se nepodařilo ověřit.")
    response.headers["Cache-Control"] = "no-store"
    return _credential_response(created, current=True)


@router.post("/credentials/authentication/options", response_model=WebauthnOptionsResponse)
async def authentication_options(
    request: Request, principal: CurrentPlatformPrincipal, response: Response
) -> WebauthnOptionsResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="platform-webauthn-authentication", subject=str(principal.user_id)
    )
    settings = get_settings()
    async with db_session(platform_operator_id=principal.user_id) as session:
        auth_session = await session.scalar(
            select(AuthSession).where(AuthSession.id == principal.session_id)
        )
        factor = await session.scalar(
            select(PlatformMfaFactor.user_id).where(
                PlatformMfaFactor.user_id == principal.user_id,
                PlatformMfaFactor.enabled_at.is_not(None),
            )
        )
        credentials = (
            await session.scalars(
                select(PlatformCredential).where(
                    PlatformCredential.user_id == principal.user_id,
                    PlatformCredential.revoked_at.is_(None),
                )
            )
        ).all()
        if (
            auth_session is None
            or factor is None
            or not _primary_is_active(auth_session)
            or not credentials
        ):
            raise ForbiddenError("Nejprve potvrďte heslo a platformové MFA.")
        challenge = await _replace_challenge(
            session,
            user_id=principal.user_id,
            session_id=principal.session_id,
            purpose="AUTHENTICATION",
        )
        options = generate_authentication_options(
            rp_id=settings.platform_webauthn_rp_id,
            challenge=challenge,
            timeout=settings.platform_webauthn_challenge_ttl_minutes * 60_000,
            allow_credentials=[
                PublicKeyCredentialDescriptor(id=item.credential_id) for item in credentials
            ],
            user_verification=UserVerificationRequirement.REQUIRED,
        )
    response.headers["Cache-Control"] = "no-store"
    return WebauthnOptionsResponse(options=options_to_json_dict(options))


@router.post("/credentials/authentication/verify", response_model=CredentialResponse)
async def verify_authentication(
    payload: AuthenticationVerifyRequest,
    request: Request,
    principal: CurrentPlatformPrincipal,
    response: Response,
) -> CredentialResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="platform-webauthn-authentication", subject=str(principal.user_id)
    )
    settings = get_settings()
    now = datetime.now(UTC)
    used: PlatformCredential | None = None
    failed = False
    async with db_session(platform_operator_id=principal.user_id) as session:
        challenge = await _consume_challenge(session, principal=principal, purpose="AUTHENTICATION")
        auth_session = await session.scalar(
            select(AuthSession).where(AuthSession.id == principal.session_id).with_for_update()
        )
        factor_user_id = await session.scalar(
            select(PlatformMfaFactor.user_id).where(
                PlatformMfaFactor.user_id == principal.user_id,
                PlatformMfaFactor.enabled_at.is_not(None),
            )
        )
        try:
            credential_id = base64url_to_bytes(str(payload.credential.get("id", "")))
            used = await session.scalar(
                select(PlatformCredential)
                .where(
                    PlatformCredential.user_id == principal.user_id,
                    PlatformCredential.credential_id == credential_id,
                    PlatformCredential.revoked_at.is_(None),
                )
                .with_for_update()
            )
            if (
                challenge is None
                or auth_session is None
                or factor_user_id is None
                or used is None
                or not _primary_is_active(auth_session)
            ):
                raise InvalidAuthenticationResponse("credential unavailable")
            verified = verify_authentication_response(
                credential=payload.credential,
                expected_challenge=challenge.challenge,
                expected_rp_id=settings.platform_webauthn_rp_id,
                expected_origin=settings.platform_webauthn_origins,
                credential_public_key=used.public_key,
                credential_current_sign_count=used.sign_count,
                require_user_verification=True,
            )
            used.sign_count = verified.new_sign_count
            used.last_used_at = now
            auth_session.platform_credential_id = used.id
            auth_session.platform_elevated_until = now + timedelta(
                minutes=settings.platform_elevation_minutes
            )
            await _audit(
                session,
                actor_user_id=principal.user_id,
                action="platform.credential_used",
                target_id=str(used.id),
            )
        except (InvalidAuthenticationResponse, ValueError, KeyError, TypeError):
            used = None
            failed = True
            await _audit(
                session,
                actor_user_id=principal.user_id,
                action="platform.credential_authentication_failed",
                success=False,
            )
    if failed or used is None:
        raise AuthenticationError("Ověření passkey se nezdařilo.")
    response.headers["Cache-Control"] = "no-store"
    return _credential_response(used, current=True)


def _credential_response(item: PlatformCredential, *, current: bool) -> CredentialResponse:
    return CredentialResponse(
        id=item.id,
        name=item.name,
        device_type=item.device_type,
        backed_up=item.backed_up,
        transports=item.transports,
        created_at=item.created_at,
        last_used_at=item.last_used_at,
        revoked_at=item.revoked_at,
        current=current,
    )


@router.get("/credentials", response_model=list[CredentialResponse])
async def list_credentials(
    principal: CurrentPlatformVaultPrincipal, response: Response
) -> list[CredentialResponse]:
    async with db_session(platform_operator_id=principal.user_id) as session:
        credentials = (
            await session.scalars(
                select(PlatformCredential)
                .where(PlatformCredential.user_id == principal.user_id)
                .order_by(PlatformCredential.created_at.desc(), PlatformCredential.id)
                .limit(50)
            )
        ).all()
    response.headers["Cache-Control"] = "no-store"
    return [
        _credential_response(item, current=item.id == principal.credential_id)
        for item in credentials
    ]


@router.patch("/credentials/{credential_id}", response_model=CredentialResponse)
async def rename_credential(
    credential_id: UUID,
    payload: CredentialRenameRequest,
    principal: CurrentPlatformVaultPrincipal,
    response: Response,
) -> CredentialResponse:
    async with db_session(platform_operator_id=principal.user_id) as session:
        item = await session.scalar(
            select(PlatformCredential).where(
                PlatformCredential.id == credential_id,
                PlatformCredential.user_id == principal.user_id,
                PlatformCredential.revoked_at.is_(None),
            )
        )
        if item is None:
            raise NotFoundError()
        item.name = _clean_name(payload.name)
        await _audit(
            session,
            actor_user_id=principal.user_id,
            action="platform.credential_renamed",
            target_id=str(item.id),
        )
    response.headers["Cache-Control"] = "no-store"
    return _credential_response(item, current=item.id == principal.credential_id)


@router.delete("/credentials/{credential_id}", response_model=CredentialActionResponse)
async def revoke_credential(
    credential_id: UUID, principal: CurrentPlatformVaultPrincipal
) -> CredentialActionResponse:
    now = datetime.now(UTC)
    async with db_session(platform_operator_id=principal.user_id) as session:
        item = await session.scalar(
            select(PlatformCredential).where(
                PlatformCredential.id == credential_id,
                PlatformCredential.user_id == principal.user_id,
                PlatformCredential.revoked_at.is_(None),
            )
        )
        if item is None:
            raise NotFoundError()
        item.revoked_at = now
        await session.execute(
            update(AuthSession)
            .where(AuthSession.platform_credential_id == item.id)
            .values(platform_credential_id=None, platform_elevated_until=None)
        )
        await _audit(
            session,
            actor_user_id=principal.user_id,
            action="platform.credential_revoked",
            target_id=str(item.id),
        )
    return CredentialActionResponse(affected_count=1)


@router.post("/credentials/actions/revoke-others", response_model=CredentialActionResponse)
async def revoke_other_credentials(
    principal: CurrentPlatformVaultPrincipal,
) -> CredentialActionResponse:
    if principal.credential_id is None:
        raise ForbiddenError("Vývojový režim nemůže hromadně měnit passkeys.")
    now = datetime.now(UTC)
    async with db_session(platform_operator_id=principal.user_id) as session:
        targets = (
            await session.scalars(
                select(PlatformCredential.id).where(
                    PlatformCredential.user_id == principal.user_id,
                    PlatformCredential.id != principal.credential_id,
                    PlatformCredential.revoked_at.is_(None),
                )
            )
        ).all()
        if targets:
            await session.execute(
                update(PlatformCredential)
                .where(PlatformCredential.id.in_(targets))
                .values(revoked_at=now)
            )
            await session.execute(
                update(AuthSession)
                .where(AuthSession.platform_credential_id.in_(targets))
                .values(platform_credential_id=None, platform_elevated_until=None)
            )
        await _audit(
            session,
            actor_user_id=principal.user_id,
            action="platform.credential_others_revoked",
            target_id=str(principal.credential_id),
            metadata={"count": len(targets)},
        )
    return CredentialActionResponse(affected_count=len(targets))
