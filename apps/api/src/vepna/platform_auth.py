"""Independent authorization dependency for the internal platform surface."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import structlog
from fastapi import Depends, Request
from sqlalchemy import func, select

from vepna.auth import AuthenticatedPrincipal, SessionPrincipal
from vepna.auth_deps import CurrentAuthenticatedPrincipal
from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import ForbiddenError
from vepna.models import AuditLog, AuthSession, PlatformCredential

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class PlatformPrincipal:
    """An ordinary authenticated principal with separately proven platform access."""

    session: AuthenticatedPrincipal | SessionPrincipal

    @property
    def user_id(self) -> UUID:
        return self.session.user_id

    @property
    def session_id(self) -> UUID:
        return self.session.session_id


@dataclass(frozen=True, slots=True)
class PlatformVaultPrincipal(PlatformPrincipal):
    """Operator whose short-lived second-door proof is currently valid."""

    credential_id: UUID | None
    development_bypass: bool = False


async def get_platform_principal(
    request: Request, principal: CurrentAuthenticatedPrincipal
) -> PlatformPrincipal:
    """Fail closed unless the dedicated, immediately revocable grant is active."""
    async with db_session() as session:
        allowed = bool(
            await session.scalar(select(func.vepna_is_platform_operator(principal.user_id)))
        )
    if not allowed:
        if principal.organization_id is not None:
            try:
                async with db_session(principal.organization_id) as session:
                    session.add(
                        AuditLog(
                            organization_id=principal.organization_id,
                            actor_user_id=principal.user_id,
                            action="platform.access_denied",
                            resource_type="platform",
                            event_metadata={},
                        )
                    )
            except Exception as error:
                logger.warning(
                    "platform_denial_audit_failed",
                    error_type=type(error).__name__,
                )
        raise ForbiddenError()
    platform_principal = PlatformPrincipal(session=principal)
    request.state.platform_principal = platform_principal
    return platform_principal


def elevation_is_active(expires_at: datetime | None) -> bool:
    return expires_at is not None and expires_at > datetime.now(UTC)


CurrentPlatformPrincipal = Annotated[PlatformPrincipal, Depends(get_platform_principal)]


async def get_platform_vault_principal(
    request: Request, principal: CurrentPlatformPrincipal
) -> PlatformVaultPrincipal:
    settings = get_settings()
    async with db_session(platform_operator_id=principal.user_id) as session:
        row = (
            await session.execute(
                select(AuthSession, PlatformCredential)
                .outerjoin(
                    PlatformCredential,
                    PlatformCredential.id == AuthSession.platform_credential_id,
                )
                .where(
                    AuthSession.id == principal.session_id,
                    AuthSession.user_id == principal.user_id,
                    AuthSession.revoked_at.is_(None),
                )
            )
        ).one_or_none()
    if row is None:
        raise ForbiddenError("Platform Control je uzamčený.")
    auth_session, credential = row
    development_bypass = bool(
        settings.platform_dev_access
        and settings.environment in {"dev", "staging"}
        and elevation_is_active(auth_session.platform_elevated_until)
    )
    credential_valid = bool(
        credential is not None
        and credential.user_id == principal.user_id
        and credential.revoked_at is None
    )
    if not elevation_is_active(auth_session.platform_elevated_until) or not (
        credential_valid or development_bypass
    ):
        raise ForbiddenError("Platform Control je uzamčený.")
    vault = PlatformVaultPrincipal(
        session=principal.session,
        credential_id=(credential.id if credential_valid and credential is not None else None),
        development_bypass=development_bypass,
    )
    request.state.platform_vault_principal = vault
    return vault


CurrentPlatformVaultPrincipal = Annotated[
    PlatformVaultPrincipal, Depends(get_platform_vault_principal)
]
