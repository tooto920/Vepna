"""Privacy-minimized, real-data operational views behind the platform vault."""

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import func, or_, select

from vepna.ai.service import get_ai_tutor_service
from vepna.config import get_settings
from vepna.db import db_session
from vepna.models import (
    AuditLog,
    AuthSession,
    Membership,
    Organization,
    PlatformAuditEvent,
    PlatformUserControl,
    User,
)
from vepna.platform_auth import CurrentPlatformVaultPrincipal

router = APIRouter(prefix="/platform", tags=["platform-operations"])


class RecentAction(BaseModel):
    action: str
    success: bool
    created_at: datetime


class OverviewResponse(BaseModel):
    total_organizations: int
    active_organizations: int
    total_users: int
    active_memberships: int
    active_sessions: int
    restricted_accounts: int
    failed_logins_24h: int
    recent_actions: list[RecentAction]


class ServiceState(BaseModel):
    state: str
    detail: str


class InfrastructureResponse(BaseModel):
    environment: str
    api: ServiceState
    web: ServiceState
    database: ServiceState
    redis: ServiceState
    ai: dict[str, Any]
    email: ServiceState


class EmailOperationsResponse(BaseModel):
    configured: bool
    provider: str
    environment_label: str
    accepted_attempts_24h: int
    failed_attempts_24h: int
    delivery_semantics: str


class SafeSessionResponse(BaseModel):
    id: UUID
    user_id: UUID
    user_email: str
    organization_id: UUID | None
    organization_name: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    user_agent: str | None
    current: bool


class SafeSessionListResponse(BaseModel):
    items: list[SafeSessionResponse]
    total: int
    limit: int
    offset: int


@router.get("/overview", response_model=OverviewResponse)
async def overview(principal: CurrentPlatformVaultPrincipal) -> OverviewResponse:
    now = datetime.now(UTC)
    since = now - timedelta(hours=24)
    async with db_session(platform_operator_id=principal.user_id) as session:
        total_orgs = int(await session.scalar(select(func.count(Organization.id))) or 0)
        active_orgs = int(
            await session.scalar(
                select(func.count(Organization.id)).where(Organization.status == "ACTIVE")
            )
            or 0
        )
        total_users = int(await session.scalar(select(func.count(User.id))) or 0)
        active_memberships = int(
            await session.scalar(
                select(func.count(Membership.user_id)).where(Membership.is_active.is_(True))
            )
            or 0
        )
        active_sessions = int(
            await session.scalar(
                select(func.count(AuthSession.id)).where(
                    AuthSession.revoked_at.is_(None), AuthSession.expires_at > now
                )
            )
            or 0
        )
        restricted = int(
            await session.scalar(
                select(func.count(PlatformUserControl.user_id)).where(
                    PlatformUserControl.state != "ACTIVE"
                )
            )
            or 0
        )
        failed_logins = int(
            await session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.action == "auth.login_failed", AuditLog.created_at >= since
                )
            )
            or 0
        )
        recent = (
            await session.scalars(
                select(PlatformAuditEvent)
                .order_by(PlatformAuditEvent.created_at.desc(), PlatformAuditEvent.id.desc())
                .limit(8)
            )
        ).all()
    return OverviewResponse(
        total_organizations=total_orgs,
        active_organizations=active_orgs,
        total_users=total_users,
        active_memberships=active_memberships,
        active_sessions=active_sessions,
        restricted_accounts=restricted,
        failed_logins_24h=failed_logins,
        recent_actions=[
            RecentAction(action=item.action, success=item.success, created_at=item.created_at)
            for item in recent
        ],
    )


@router.get("/infrastructure", response_model=InfrastructureResponse)
async def infrastructure(
    principal: CurrentPlatformVaultPrincipal,
) -> InfrastructureResponse:
    del principal
    settings = get_settings()
    redis_ok = False
    client = Redis.from_url(settings.redis_url, socket_connect_timeout=1.5, socket_timeout=1.5)
    try:
        redis_ok = bool(await client.ping())
    except Exception:
        redis_ok = False
    finally:
        await client.aclose()
    try:
        ai_status = asdict(await get_ai_tutor_service().status(include_diagnostics=True))
    except Exception:
        ai_status = {
            "state": "unavailable",
            "available": False,
            "message": "Stav AI provideru se nepodařilo bezpečně ověřit.",
        }
    email_configured = settings.email_provider != "disabled"
    return InfrastructureResponse(
        environment=settings.environment,
        api=ServiceState(state="AVAILABLE", detail="Proces API obsluhuje tento požadavek."),
        web=ServiceState(
            state="NOT_VERIFIED",
            detail="API nemá důvěryhodný aktivní probe pro webovou vrstvu.",
        ),
        database=ServiceState(state="AVAILABLE", detail="Dotazy Operations HQ uspěly."),
        redis=ServiceState(
            state="AVAILABLE" if redis_ok else "UNAVAILABLE",
            detail="Redis PING uspěl." if redis_ok else "Redis PING neuspěl.",
        ),
        ai=ai_status,
        email=ServiceState(
            state="CONFIGURED" if email_configured else "NOT_CONFIGURED",
            detail=f"Provider: {settings.email_provider}",
        ),
    )


@router.get("/email", response_model=EmailOperationsResponse)
async def email_operations(
    principal: CurrentPlatformVaultPrincipal,
) -> EmailOperationsResponse:
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(hours=24)
    async with db_session(platform_operator_id=principal.user_id) as session:
        accepted = int(
            await session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.created_at >= since,
                    AuditLog.action.like("%email_accepted"),
                )
            )
            or 0
        )
        failed = int(
            await session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.created_at >= since,
                    AuditLog.action.like("%email_failed"),
                )
            )
            or 0
        )
    return EmailOperationsResponse(
        configured=settings.email_provider != "disabled",
        provider=settings.email_provider,
        environment_label=(
            "DEVELOPMENT" if settings.environment == "dev" else settings.environment.upper()
        ),
        accepted_attempts_24h=accepted,
        failed_attempts_24h=failed,
        delivery_semantics="Přijato transportem; potvrzení doručení do schránky není k dispozici.",
    )


@router.get("/sessions", response_model=SafeSessionListResponse)
async def sessions(
    principal: CurrentPlatformVaultPrincipal,
    response: Response,
    q: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> SafeSessionListResponse:
    filters: list[Any] = []
    if q:
        prefix = f"{q.strip().lower()}%"
        filters.append(or_(User.email.like(prefix), func.lower(User.display_name).like(prefix)))
    async with db_session(platform_operator_id=principal.user_id) as session:
        total = int(
            await session.scalar(
                select(func.count(AuthSession.id))
                .join(User, User.id == AuthSession.user_id)
                .where(*filters)
            )
            or 0
        )
        rows = (
            await session.execute(
                select(AuthSession, User, Organization)
                .join(User, User.id == AuthSession.user_id)
                .outerjoin(Organization, Organization.id == AuthSession.organization_id)
                .where(*filters)
                .order_by(AuthSession.created_at.desc(), AuthSession.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
    response.headers["Cache-Control"] = "no-store"
    return SafeSessionListResponse(
        items=[
            SafeSessionResponse(
                id=item.id,
                user_id=user.id,
                user_email=user.email,
                organization_id=item.organization_id,
                organization_name=organization.name if organization else None,
                created_at=item.created_at,
                last_seen_at=item.last_seen_at,
                expires_at=item.expires_at,
                revoked_at=item.revoked_at,
                user_agent=item.user_agent,
                current=item.id == principal.session_id,
            )
            for item, user, organization in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
