"""Independent authorization dependency for the internal platform surface."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import func, select

from vepna.auth import SessionPrincipal
from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.errors import ForbiddenError


@dataclass(frozen=True, slots=True)
class PlatformPrincipal:
    """An ordinary authenticated principal with separately proven platform access."""

    session: SessionPrincipal

    @property
    def user_id(self) -> UUID:
        return self.session.user_id

    @property
    def session_id(self) -> UUID:
        return self.session.session_id


async def get_platform_principal(
    request: Request, principal: CurrentPrincipal
) -> PlatformPrincipal:
    """Fail closed unless the dedicated, immediately revocable grant is active."""
    async with db_session() as session:
        allowed = bool(
            await session.scalar(select(func.vepna_is_platform_operator(principal.user_id)))
        )
    if not allowed:
        raise ForbiddenError()
    platform_principal = PlatformPrincipal(session=principal)
    request.state.platform_principal = platform_principal
    return platform_principal


def elevation_is_active(expires_at: datetime | None) -> bool:
    return expires_at is not None and expires_at > datetime.now(UTC)


CurrentPlatformPrincipal = Annotated[PlatformPrincipal, Depends(get_platform_principal)]
