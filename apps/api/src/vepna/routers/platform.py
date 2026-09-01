"""High-privilege internal platform control endpoints.

Every endpoint requires a dedicated platform-operator grant in addition to a
normal tenant session. Destructive actions are staged by the browser and sent
as one bounded transaction only after explicit operator approval.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from vepna.auth import verify_password
from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    VepnaError,
)
from vepna.models import (
    AuditLog,
    AuthSession,
    ClassMembership,
    Membership,
    Organization,
    PlatformAuditEvent,
    PlatformUserControl,
    SchoolClass,
    TeacherClassAssignment,
    User,
)
from vepna.platform_auth import CurrentPlatformPrincipal, elevation_is_active
from vepna.rate_limit import enforce_sensitive_action_rate_limit

router = APIRouter(prefix="/platform", tags=["platform-control"])

AccountState = Literal["ACTIVE", "SUSPENDED", "BLOCKED", "DEACTIVATED", "DELETION_PENDING"]
PlatformAction = Literal[
    "SUSPEND_USER",
    "REACTIVATE_USER",
    "REVOKE_SESSIONS",
    "BLOCK_USER",
    "DEACTIVATE_USER",
    "TERMINATE_MEMBERSHIP",
    "REQUEST_DELETION",
]
_HIGH_RISK = {
    "BLOCK_USER",
    "DEACTIVATE_USER",
    "TERMINATE_MEMBERSHIP",
    "REQUEST_DELETION",
    "REACTIVATE_USER",
}
_REASON_REQUIRED = _HIGH_RISK | {"SUSPEND_USER"}
_MAX_BATCH_SIZE = 25


class PlatformAccessResponse(BaseModel):
    user_id: UUID
    elevated: bool
    elevated_until: datetime | None
    mfa_status: Literal["NOT_YET_COMPLETE"] = "NOT_YET_COMPLETE"


class ElevateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=1024)


class MembershipSummary(BaseModel):
    organization_id: UUID
    organization_name: str
    role: str
    active: bool


class PlatformUserResponse(BaseModel):
    id: UUID
    email: str
    display_name: str
    state: AccountState
    state_reason: str | None
    suspended_until: datetime | None
    created_at: datetime
    active_session_count: int
    memberships: list[MembershipSummary]


class PlatformUserListResponse(BaseModel):
    items: list[PlatformUserResponse]
    total: int
    limit: int
    offset: int


class OrganizationSummary(BaseModel):
    id: UUID
    name: str
    slug: str
    status: str
    created_at: datetime
    member_count: int
    active_member_count: int
    class_count: int


class OrganizationListResponse(BaseModel):
    items: list[OrganizationSummary]
    total: int
    limit: int
    offset: int


class AuditEventResponse(BaseModel):
    id: UUID
    actor_user_id: UUID
    action: str
    target_type: str
    target_id: str | None
    target_organization_id: UUID | None
    success: bool
    metadata: dict[str, Any]
    created_at: datetime


class SecuritySummaryResponse(BaseModel):
    restricted_accounts: dict[str, int]
    failed_logins_24h: int
    recent_platform_failures: int


class PendingActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: PlatformAction
    target_user_id: UUID
    organization_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=1000)
    suspended_until: datetime | None = None
    confirmation: str | None = Field(default=None, max_length=320)

    @model_validator(mode="after")
    def validate_action(self) -> "PendingActionRequest":
        if self.action == "TERMINATE_MEMBERSHIP" and self.organization_id is None:
            raise ValueError("organization_id is required for membership termination")
        if self.action != "TERMINATE_MEMBERSHIP" and self.organization_id is not None:
            raise ValueError("organization_id is only valid for membership termination")
        normalized_reason = " ".join((self.reason or "").split())
        if self.action in _REASON_REQUIRED and len(normalized_reason) < 3:
            raise ValueError("a meaningful reason is required")
        self.reason = normalized_reason or None
        if self.action == "SUSPEND_USER" and self.suspended_until is not None:
            now = datetime.now(UTC)
            value = self.suspended_until
            if value.tzinfo is None:
                value = value.replace(tzinfo=UTC)
            if value <= now or value > now + timedelta(days=365):
                raise ValueError("suspended_until must be within the next 365 days")
            self.suspended_until = value
        elif self.suspended_until is not None:
            raise ValueError("suspended_until is only valid for suspension")
        if self.action == "REQUEST_DELETION":
            if not self.confirmation or not self.confirmation.strip():
                raise ValueError("exact target confirmation is required")
            self.confirmation = self.confirmation.strip().lower()
        elif self.confirmation is not None:
            raise ValueError("confirmation is only valid for deletion requests")
        return self


class ApplyActionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actions: list[PendingActionRequest] = Field(min_length=1, max_length=_MAX_BATCH_SIZE)

    @model_validator(mode="after")
    def reject_duplicates(self) -> "ApplyActionsRequest":
        keys = [(item.action, item.target_user_id, item.organization_id) for item in self.actions]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate actions are not allowed")
        state_actions = {
            "SUSPEND_USER",
            "REACTIVATE_USER",
            "BLOCK_USER",
            "DEACTIVATE_USER",
            "REQUEST_DELETION",
        }
        by_user: dict[UUID, set[str]] = {}
        for item in self.actions:
            if item.action in state_actions or item.action == "TERMINATE_MEMBERSHIP":
                by_user.setdefault(item.target_user_id, set()).add(item.action)
        if any(
            len(actions & state_actions) > 1
            or (bool(actions & state_actions) and "TERMINATE_MEMBERSHIP" in actions)
            for actions in by_user.values()
        ):
            raise ValueError("conflicting account and membership actions are not allowed")
        deletion_requests = [item for item in self.actions if item.action == "REQUEST_DELETION"]
        if deletion_requests and len(self.actions) != 1:
            raise ValueError("a deletion request must be reviewed and applied separately")
        return self


class ApplyActionsResponse(BaseModel):
    applied_count: int
    revoked_session_count: int


def _effective_state(control: PlatformUserControl | None, now: datetime) -> AccountState:
    if control is None:
        return "ACTIVE"
    if (
        control.state == "SUSPENDED"
        and control.suspended_until is not None
        and control.suspended_until <= now
    ):
        return "ACTIVE"
    return control.state  # type: ignore[return-value]


async def _add_audit(
    session: AsyncSession,
    *,
    actor_user_id: UUID,
    action: str,
    target_type: str,
    target_id: str | None = None,
    organization_id: UUID | None = None,
    success: bool = True,
    metadata: dict[str, Any] | None = None,
) -> None:
    session.add(
        PlatformAuditEvent(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            target_organization_id=organization_id,
            success=success,
            event_metadata=metadata or {},
        )
    )


async def _session_elevation(session: AsyncSession, session_id: UUID) -> datetime | None:
    return await session.scalar(
        select(AuthSession.platform_elevated_until).where(AuthSession.id == session_id)
    )


@router.get("/access", response_model=PlatformAccessResponse)
async def platform_access(
    principal: CurrentPlatformPrincipal, response: Response
) -> PlatformAccessResponse:
    async with db_session(platform_operator_id=principal.user_id) as session:
        elevated_until = await _session_elevation(session, principal.session_id)
        await _add_audit(
            session,
            actor_user_id=principal.user_id,
            action="platform.accessed",
            target_type="platform",
        )
    response.headers["Cache-Control"] = "no-store"
    return PlatformAccessResponse(
        user_id=principal.user_id,
        elevated=elevation_is_active(elevated_until),
        elevated_until=elevated_until,
    )


@router.post("/elevate", response_model=PlatformAccessResponse)
async def elevate_platform_session(
    payload: ElevateRequest,
    request: Request,
    principal: CurrentPlatformPrincipal,
    response: Response,
) -> PlatformAccessResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="platform-reauth", subject=str(principal.user_id)
    )
    failed = False
    elevated_until: datetime | None = None
    async with db_session(
        principal.session.organization_id, platform_operator_id=principal.user_id
    ) as session:
        user = await session.scalar(select(User).where(User.id == principal.user_id))
        auth_session = await session.scalar(
            select(AuthSession).where(
                AuthSession.id == principal.session_id,
                AuthSession.revoked_at.is_(None),
            )
        )
        if (
            user is None
            or auth_session is None
            or not verify_password(user.password_hash, payload.current_password)
        ):
            failed = True
            await _add_audit(
                session,
                actor_user_id=principal.user_id,
                action="platform.elevation_failed",
                target_type="session",
                target_id=str(principal.session_id),
                success=False,
            )
        else:
            elevated_until = datetime.now(UTC) + timedelta(
                minutes=get_settings().platform_elevation_minutes
            )
            auth_session.platform_elevated_until = elevated_until
            await _add_audit(
                session,
                actor_user_id=principal.user_id,
                action="platform.elevated",
                target_type="session",
                target_id=str(principal.session_id),
                metadata={"window_minutes": get_settings().platform_elevation_minutes},
            )
    if failed or elevated_until is None:
        raise AuthenticationError("Ověření se nezdařilo.")
    response.headers["Cache-Control"] = "no-store"
    return PlatformAccessResponse(
        user_id=principal.user_id,
        elevated=True,
        elevated_until=elevated_until,
    )


@router.get("/users", response_model=PlatformUserListResponse)
async def list_platform_users(
    principal: CurrentPlatformPrincipal,
    q: str | None = Query(default=None, min_length=1, max_length=100),
    account_state: AccountState | None = Query(default=None, alias="status"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> PlatformUserListResponse:
    now = datetime.now(UTC)
    async with db_session(platform_operator_id=principal.user_id) as session:
        effective_state = case(
            (
                and_(
                    PlatformUserControl.state == "SUSPENDED",
                    PlatformUserControl.suspended_until.is_not(None),
                    PlatformUserControl.suspended_until <= now,
                ),
                "ACTIVE",
            ),
            else_=func.coalesce(PlatformUserControl.state, "ACTIVE"),
        )
        filters: list[Any] = []
        if q:
            prefix = f"{q.strip().lower()}%"
            filters.append(or_(func.lower(User.display_name).like(prefix), User.email.like(prefix)))
        if account_state:
            filters.append(effective_state == account_state)
        base = (
            select(User, PlatformUserControl)
            .outerjoin(PlatformUserControl, PlatformUserControl.user_id == User.id)
            .where(*filters)
        )
        total = await session.scalar(select(func.count()).select_from(base.subquery()))
        rows = (
            (
                await session.execute(
                    base.order_by(func.lower(User.display_name), User.id)
                    .limit(limit)
                    .offset(offset)
                )
            ).tuples()
        ).all()
        user_ids = [user.id for user, _ in rows]
        membership_rows = (
            await session.execute(
                select(Membership, Organization)
                .join(Organization, Organization.id == Membership.organization_id)
                .where(Membership.user_id.in_(user_ids))
                .order_by(Organization.name, Organization.id)
            )
        ).all()
        session_rows = (
            await session.execute(
                select(AuthSession.user_id, func.count(AuthSession.id))
                .where(
                    AuthSession.user_id.in_(user_ids),
                    AuthSession.revoked_at.is_(None),
                    AuthSession.expires_at > now,
                )
                .group_by(AuthSession.user_id)
            )
        ).all()
        await _add_audit(
            session,
            actor_user_id=principal.user_id,
            action="platform.users_listed",
            target_type="user_directory",
            metadata={"filtered": bool(q or account_state), "result_count": len(rows)},
        )

    memberships: dict[UUID, list[MembershipSummary]] = {user_id: [] for user_id in user_ids}
    for membership, organization in membership_rows:
        memberships[membership.user_id].append(
            MembershipSummary(
                organization_id=organization.id,
                organization_name=organization.name,
                role=membership.role,
                active=membership.is_active,
            )
        )
    session_counts = {user_id: int(count) for user_id, count in session_rows}
    return PlatformUserListResponse(
        items=[
            PlatformUserResponse(
                id=user.id,
                email=user.email,
                display_name=user.display_name,
                state=_effective_state(control, now),
                state_reason=control.reason if control else None,
                suspended_until=control.suspended_until if control else None,
                created_at=user.created_at,
                active_session_count=session_counts.get(user.id, 0),
                memberships=memberships[user.id],
            )
            for user, control in rows
        ],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.get("/organizations", response_model=OrganizationListResponse)
async def list_platform_organizations(
    principal: CurrentPlatformPrincipal,
    q: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> OrganizationListResponse:
    async with db_session(platform_operator_id=principal.user_id) as session:
        filters = []
        if q:
            prefix = f"{q.strip().lower()}%"
            filters.append(
                or_(
                    func.lower(Organization.name).like(prefix),
                    Organization.slug.like(prefix),
                )
            )
        total = await session.scalar(select(func.count(Organization.id)).where(*filters))
        organizations = (
            await session.scalars(
                select(Organization)
                .where(*filters)
                .order_by(func.lower(Organization.name), Organization.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
        ids = [item.id for item in organizations]
        member_rows = (
            await session.execute(
                select(
                    Membership.organization_id,
                    func.count(Membership.user_id),
                    func.count(Membership.user_id).filter(Membership.is_active.is_(True)),
                )
                .where(Membership.organization_id.in_(ids))
                .group_by(Membership.organization_id)
            )
        ).all()
        class_rows = (
            await session.execute(
                select(SchoolClass.organization_id, func.count(SchoolClass.id))
                .where(SchoolClass.organization_id.in_(ids))
                .group_by(SchoolClass.organization_id)
            )
        ).all()
    members = {
        org: (int(all_count), int(active_count)) for org, all_count, active_count in member_rows
    }
    classes = {org: int(count) for org, count in class_rows}
    return OrganizationListResponse(
        items=[
            OrganizationSummary(
                id=item.id,
                name=item.name,
                slug=item.slug,
                status=item.status,
                created_at=item.created_at,
                member_count=members.get(item.id, (0, 0))[0],
                active_member_count=members.get(item.id, (0, 0))[1],
                class_count=classes.get(item.id, 0),
            )
            for item in organizations
        ],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.get("/security", response_model=SecuritySummaryResponse)
async def platform_security_summary(
    principal: CurrentPlatformPrincipal,
) -> SecuritySummaryResponse:
    since = datetime.now(UTC) - timedelta(hours=24)
    async with db_session(platform_operator_id=principal.user_id) as session:
        state_rows = (
            await session.execute(
                select(PlatformUserControl.state, func.count(PlatformUserControl.user_id))
                .where(PlatformUserControl.state != "ACTIVE")
                .group_by(PlatformUserControl.state)
            )
        ).all()
        failed_logins = await session.scalar(
            select(func.count(AuditLog.id)).where(
                AuditLog.action == "auth.login_failed", AuditLog.created_at >= since
            )
        )
        platform_failures = await session.scalar(
            select(func.count(PlatformAuditEvent.id)).where(
                PlatformAuditEvent.success.is_(False), PlatformAuditEvent.created_at >= since
            )
        )
    return SecuritySummaryResponse(
        restricted_accounts={state: int(count) for state, count in state_rows},
        failed_logins_24h=int(failed_logins or 0),
        recent_platform_failures=int(platform_failures or 0),
    )


@router.get("/audit", response_model=list[AuditEventResponse])
async def list_platform_audit(
    principal: CurrentPlatformPrincipal,
    action: str | None = Query(default=None, min_length=1, max_length=120),
    actor_user_id: UUID | None = None,
    target: str | None = Query(default=None, min_length=1, max_length=120),
    organization_id: UUID | None = None,
    success: bool | None = None,
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100_000),
) -> list[AuditEventResponse]:
    if created_after and created_before and created_after > created_before:
        raise ConflictError("Začátek časového filtru musí být před jeho koncem.")
    async with db_session(platform_operator_id=principal.user_id) as session:
        filters = []
        if action:
            filters.append(PlatformAuditEvent.action == action)
        if actor_user_id:
            filters.append(PlatformAuditEvent.actor_user_id == actor_user_id)
        if target:
            filters.append(PlatformAuditEvent.target_id == target)
        if organization_id:
            filters.append(PlatformAuditEvent.target_organization_id == organization_id)
        if success is not None:
            filters.append(PlatformAuditEvent.success.is_(success))
        if created_after:
            filters.append(PlatformAuditEvent.created_at >= created_after)
        if created_before:
            filters.append(PlatformAuditEvent.created_at <= created_before)
        events = (
            await session.scalars(
                select(PlatformAuditEvent)
                .where(*filters)
                .order_by(PlatformAuditEvent.created_at.desc(), PlatformAuditEvent.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
    return [
        AuditEventResponse(
            id=item.id,
            actor_user_id=item.actor_user_id,
            action=item.action,
            target_type=item.target_type,
            target_id=item.target_id,
            target_organization_id=item.target_organization_id,
            success=item.success,
            metadata=item.event_metadata,
            created_at=item.created_at,
        )
        for item in events
    ]


async def _revoke_sessions(session: AsyncSession, user_id: UUID, now: datetime) -> int:
    result = await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now, platform_elevated_until=None)
    )
    return int(result.rowcount or 0)


async def _set_account_state(
    session: AsyncSession,
    *,
    actor_user_id: UUID,
    user_id: UUID,
    state: AccountState,
    reason: str | None,
    suspended_until: datetime | None,
) -> None:
    control = await session.scalar(
        select(PlatformUserControl).where(PlatformUserControl.user_id == user_id)
    )
    now = datetime.now(UTC)
    current = _effective_state(control, now)
    if current == state:
        raise ConflictError("Účet je již v požadovaném stavu.")
    if control is None:
        control = PlatformUserControl(
            user_id=user_id,
            state=state,
            reason=reason,
            suspended_until=suspended_until,
            updated_by_user_id=actor_user_id,
        )
        session.add(control)
    else:
        control.state = state
        control.reason = reason
        control.suspended_until = suspended_until
        control.updated_by_user_id = actor_user_id
        control.updated_at = now


async def _apply_action(
    session: AsyncSession,
    *,
    actor_user_id: UUID,
    item: PendingActionRequest,
    now: datetime,
) -> int:
    user = await session.scalar(select(User).where(User.id == item.target_user_id))
    if user is None:
        raise NotFoundError()
    if item.action == "REQUEST_DELETION" and item.confirmation != user.email:
        raise ConflictError("Potvrzení cílového účtu neodpovídá.")
    if item.target_user_id == actor_user_id and item.action != "REVOKE_SESSIONS":
        raise ConflictError("Platformový operátor nemůže touto dávkou omezit vlastní účet.")

    revoked = 0
    if item.action == "SUSPEND_USER":
        await _set_account_state(
            session,
            actor_user_id=actor_user_id,
            user_id=user.id,
            state="SUSPENDED",
            reason=item.reason,
            suspended_until=item.suspended_until,
        )
        revoked = await _revoke_sessions(session, user.id, now)
    elif item.action == "REACTIVATE_USER":
        await _set_account_state(
            session,
            actor_user_id=actor_user_id,
            user_id=user.id,
            state="ACTIVE",
            reason=item.reason,
            suspended_until=None,
        )
    elif item.action == "REVOKE_SESSIONS":
        revoked = await _revoke_sessions(session, user.id, now)
    elif item.action in {"BLOCK_USER", "DEACTIVATE_USER", "REQUEST_DELETION"}:
        if item.action == "BLOCK_USER":
            target_state: AccountState = "BLOCKED"
        elif item.action == "DEACTIVATE_USER":
            target_state = "DEACTIVATED"
        else:
            target_state = "DELETION_PENDING"
        await _set_account_state(
            session,
            actor_user_id=actor_user_id,
            user_id=user.id,
            state=target_state,
            reason=item.reason,
            suspended_until=None,
        )
        revoked = await _revoke_sessions(session, user.id, now)
    else:
        if item.organization_id is None:
            raise NotFoundError()
        membership = await session.scalar(
            select(Membership).where(
                Membership.organization_id == item.organization_id,
                Membership.user_id == user.id,
                Membership.is_active.is_(True),
            )
        )
        if membership is None:
            raise NotFoundError()
        membership.is_active = False
        membership.deactivated_at = now
        await session.execute(
            delete(ClassMembership).where(
                ClassMembership.organization_id == item.organization_id,
                ClassMembership.student_user_id == user.id,
            )
        )
        await session.execute(
            delete(TeacherClassAssignment).where(
                TeacherClassAssignment.organization_id == item.organization_id,
                TeacherClassAssignment.teacher_user_id == user.id,
            )
        )
        result = await session.execute(
            update(AuthSession)
            .where(
                AuthSession.organization_id == item.organization_id,
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, platform_elevated_until=None)
        )
        revoked = int(result.rowcount or 0)

    await _add_audit(
        session,
        actor_user_id=actor_user_id,
        action=f"platform.action.{item.action.lower()}",
        target_type="membership" if item.action == "TERMINATE_MEMBERSHIP" else "user",
        target_id=str(user.id),
        organization_id=item.organization_id,
        metadata={"reason": item.reason, "sessions_revoked": revoked},
    )
    return revoked


@router.post("/actions/apply", response_model=ApplyActionsResponse)
async def apply_platform_actions(
    payload: ApplyActionsRequest,
    request: Request,
    principal: CurrentPlatformPrincipal,
) -> ApplyActionsResponse:
    await enforce_sensitive_action_rate_limit(
        request, scope="platform-actions", subject=str(principal.user_id)
    )
    now = datetime.now(UTC)
    revoked = 0
    elevation_denied = False
    try:
        async with db_session(platform_operator_id=principal.user_id) as session:
            if any(item.action in _HIGH_RISK for item in payload.actions):
                elevated_until = await _session_elevation(session, principal.session_id)
                if not elevation_is_active(elevated_until):
                    elevation_denied = True
                    await _add_audit(
                        session,
                        actor_user_id=principal.user_id,
                        action="platform.batch_denied",
                        target_type="action_batch",
                        success=False,
                        metadata={
                            "reason": "elevation_required",
                            "action_count": len(payload.actions),
                        },
                    )
                else:
                    for item in payload.actions:
                        revoked += await _apply_action(
                            session,
                            actor_user_id=principal.user_id,
                            item=item,
                            now=now,
                        )
            else:
                for item in payload.actions:
                    revoked += await _apply_action(
                        session,
                        actor_user_id=principal.user_id,
                        item=item,
                        now=now,
                    )
    except VepnaError as exc:
        async with db_session(platform_operator_id=principal.user_id) as audit_session:
            await _add_audit(
                audit_session,
                actor_user_id=principal.user_id,
                action="platform.batch_failed",
                target_type="action_batch",
                success=False,
                metadata={
                    "failure_type": type(exc).__name__,
                    "action_count": len(payload.actions),
                },
            )
        raise
    if elevation_denied:
        raise ForbiddenError("Tato akce vyžaduje nové ověření heslem.")
    return ApplyActionsResponse(applied_count=len(payload.actions), revoked_session_count=revoked)
