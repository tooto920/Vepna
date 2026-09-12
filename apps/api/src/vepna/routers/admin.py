"""School-admin member lifecycle and bounded organization operations."""

from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from vepna.account_security import deliver_invitation
from vepna.auth import hash_password, hash_session_token, new_session_token, normalize_email
from vepna.auth_deps import CurrentPrincipal
from vepna.config import get_settings
from vepna.db import db_session
from vepna.errors import ConflictError, NotFoundError
from vepna.models import (
    AuditLog,
    AuthSession,
    ClassMembership,
    MemberActivationToken,
    Membership,
    Organization,
    SchoolClass,
    TeacherClassAssignment,
    User,
)
from vepna.pagination import PaginationParams
from vepna.policy import require_role
from vepna.rate_limit import enforce_sensitive_action_rate_limit

router = APIRouter(prefix="/admin", tags=["admin"])
_MANAGEABLE_ROLES = {"STUDENT", "TEACHER"}
_MAX_BULK_MEMBERS = 50

MemberStatus = Literal[
    "PROVISIONED", "INVITATION_SENT", "INVITATION_EXPIRED", "ACTIVE", "DEACTIVATED"
]
MemberRole = Literal["STUDENT", "TEACHER"]


class MemberClassSummary(BaseModel):
    id: UUID
    name: str
    assignment_type: Literal["STUDENT", "TEACHER"]


class AdminMemberResponse(BaseModel):
    user_id: UUID
    email: str
    display_name: str
    role: str
    status: MemberStatus
    created_at: datetime
    activated_at: datetime | None
    deactivated_at: datetime | None
    active_session_count: int
    classes: list[MemberClassSummary]
    invitation_expires_at: datetime | None = None
    invitation_delivery_status: Literal["PENDING", "ACCEPTED", "FAILED"] | None = None


class AdminMemberListResponse(BaseModel):
    items: list[AdminMemberResponse]
    total: int
    limit: int
    offset: int


class ProvisionMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=1, max_length=160)
    role: MemberRole

    @field_validator("email")
    @classmethod
    def normalize_member_email(cls, value: str) -> str:
        try:
            return normalize_email(value)
        except ValueError as exc:
            raise ValueError("email must be a valid address") from exc

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("display name must not be blank")
        return normalized


class ProvisionMemberResponse(BaseModel):
    member: AdminMemberResponse
    activation_token: str | None
    activation_expires_at: datetime | None


class UpdateRoleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: MemberRole


class BulkMemberRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["DEACTIVATE", "REACTIVATE"]
    user_ids: list[UUID] = Field(min_length=1, max_length=_MAX_BULK_MEMBERS)

    @field_validator("user_ids")
    @classmethod
    def reject_duplicate_ids(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("user_ids must not contain duplicates")
        return value


class BulkResult(BaseModel):
    action: str
    affected_count: int


class AuditEventResponse(BaseModel):
    id: UUID
    actor_user_id: UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    metadata: dict[str, object]
    created_at: datetime


def _member_status(
    user: User, membership: Membership, activation: MemberActivationToken | None = None
) -> MemberStatus:
    if not membership.is_active:
        return "DEACTIVATED"
    if not user.is_active or membership.activated_at is None:
        if activation is not None and activation.revoked_at is None and activation.used_at is None:
            if activation.expires_at <= datetime.now(UTC):
                return "INVITATION_EXPIRED"
            if activation.delivery_status in {"PENDING", "ACCEPTED", "FAILED"}:
                return "INVITATION_SENT"
        return "PROVISIONED"
    return "ACTIVE"


async def _load_member(
    session: AsyncSession, organization_id: UUID, user_id: UUID
) -> tuple[User, Membership]:
    row = (
        (
            await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    Membership.organization_id == organization_id,
                    Membership.user_id == user_id,
                )
            )
        ).tuples()
    ).one_or_none()
    if row is None:
        raise NotFoundError()
    return row


async def _member_responses(
    session: AsyncSession,
    organization_id: UUID,
    rows: list[tuple[User, Membership]],
) -> list[AdminMemberResponse]:
    user_ids = [user.id for user, _ in rows]
    if not user_ids:
        return []
    student_rows = (
        await session.execute(
            select(ClassMembership.student_user_id, SchoolClass.id, SchoolClass.name)
            .join(
                SchoolClass,
                (SchoolClass.organization_id == ClassMembership.organization_id)
                & (SchoolClass.id == ClassMembership.class_id),
            )
            .where(
                ClassMembership.organization_id == organization_id,
                ClassMembership.student_user_id.in_(user_ids),
                SchoolClass.archived_at.is_(None),
            )
            .order_by(SchoolClass.name, SchoolClass.id)
        )
    ).all()
    teacher_rows = (
        await session.execute(
            select(TeacherClassAssignment.teacher_user_id, SchoolClass.id, SchoolClass.name)
            .join(
                SchoolClass,
                (SchoolClass.organization_id == TeacherClassAssignment.organization_id)
                & (SchoolClass.id == TeacherClassAssignment.class_id),
            )
            .where(
                TeacherClassAssignment.organization_id == organization_id,
                TeacherClassAssignment.teacher_user_id.in_(user_ids),
                SchoolClass.archived_at.is_(None),
            )
            .order_by(SchoolClass.name, SchoolClass.id)
        )
    ).all()
    now = datetime.now(UTC)
    session_rows = (
        await session.execute(
            select(AuthSession.user_id, func.count(AuthSession.id))
            .where(
                AuthSession.organization_id == organization_id,
                AuthSession.user_id.in_(user_ids),
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .group_by(AuthSession.user_id)
        )
    ).all()
    classes: dict[UUID, list[MemberClassSummary]] = {user_id: [] for user_id in user_ids}
    for user_id, class_id, class_name in student_rows:
        classes[user_id].append(
            MemberClassSummary(id=class_id, name=class_name, assignment_type="STUDENT")
        )
    for user_id, class_id, class_name in teacher_rows:
        classes[user_id].append(
            MemberClassSummary(id=class_id, name=class_name, assignment_type="TEACHER")
        )
    counts = {user_id: int(count) for user_id, count in session_rows}
    activation_rows = (
        await session.scalars(
            select(MemberActivationToken)
            .where(
                MemberActivationToken.organization_id == organization_id,
                MemberActivationToken.user_id.in_(user_ids),
            )
            .order_by(
                MemberActivationToken.user_id,
                MemberActivationToken.created_at.desc(),
                MemberActivationToken.id.desc(),
            )
        )
    ).all()
    latest_activation: dict[UUID, MemberActivationToken] = {}
    for activation in activation_rows:
        latest_activation.setdefault(activation.user_id, activation)
    return [
        AdminMemberResponse(
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=membership.role,
            status=_member_status(user, membership, latest_activation.get(user.id)),
            created_at=membership.created_at,
            activated_at=membership.activated_at,
            deactivated_at=membership.deactivated_at,
            active_session_count=counts.get(user.id, 0),
            classes=classes[user.id],
            invitation_expires_at=(
                latest_activation[user.id].expires_at if user.id in latest_activation else None
            ),
            invitation_delivery_status=(
                cast(
                    Literal["PENDING", "ACCEPTED", "FAILED"],
                    latest_activation[user.id].delivery_status,
                )
                if user.id in latest_activation
                else None
            ),
        )
        for user, membership in rows
    ]


async def _single_member_response(
    session: AsyncSession, organization_id: UUID, user: User, membership: Membership
) -> AdminMemberResponse:
    return (await _member_responses(session, organization_id, [(user, membership)]))[0]


async def _issue_activation_token(
    session: AsyncSession, *, organization_id: UUID, user_id: UUID, actor_user_id: UUID
) -> tuple[str, datetime, UUID]:
    now = datetime.now(UTC)
    await session.execute(
        update(MemberActivationToken)
        .where(
            MemberActivationToken.organization_id == organization_id,
            MemberActivationToken.user_id == user_id,
            MemberActivationToken.used_at.is_(None),
        )
        .values(revoked_at=now)
    )
    raw_token = new_session_token()
    expires_at = now + timedelta(hours=get_settings().member_activation_ttl_hours)
    token = MemberActivationToken(
        organization_id=organization_id,
        user_id=user_id,
        token_hash=hash_session_token(raw_token),
        expires_at=expires_at,
        created_by_user_id=actor_user_id,
    )
    session.add(token)
    await session.flush()
    return raw_token, expires_at, token.id


async def _revoke_member_sessions(
    session: AsyncSession, organization_id: UUID, user_id: UUID, now: datetime
) -> int:
    result = await session.execute(
        update(AuthSession)
        .where(
            AuthSession.organization_id == organization_id,
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    return int(result.rowcount or 0)


async def _clear_class_access(
    session: AsyncSession, organization_id: UUID, user_id: UUID
) -> tuple[int, int]:
    students = await session.execute(
        delete(ClassMembership).where(
            ClassMembership.organization_id == organization_id,
            ClassMembership.student_user_id == user_id,
        )
    )
    teachers = await session.execute(
        delete(TeacherClassAssignment).where(
            TeacherClassAssignment.organization_id == organization_id,
            TeacherClassAssignment.teacher_user_id == user_id,
        )
    )
    return int(students.rowcount or 0), int(teachers.rowcount or 0)


def _assert_manageable(principal: CurrentPrincipal, membership: Membership) -> None:
    if membership.user_id == principal.user_id or membership.role not in _MANAGEABLE_ROLES:
        raise NotFoundError()


@router.get("/members", response_model=AdminMemberListResponse)
async def list_members(
    principal: CurrentPrincipal,
    pagination: PaginationParams,
    q: str | None = Query(default=None, min_length=1, max_length=100),
    role: Literal["STUDENT", "TEACHER", "SCHOOL_ADMIN"] | None = None,
    member_status: MemberStatus | None = Query(default=None, alias="status"),
) -> AdminMemberListResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        filters = [Membership.organization_id == principal.organization_id]
        if q:
            prefix = f"{q.strip().lower()}%"
            filters.append(or_(func.lower(User.display_name).like(prefix), User.email.like(prefix)))
        if role:
            filters.append(Membership.role == role)
        if member_status == "ACTIVE":
            filters.extend(
                [
                    Membership.is_active.is_(True),
                    User.is_active.is_(True),
                    Membership.activated_at.is_not(None),
                ]
            )
        elif member_status in {"PROVISIONED", "INVITATION_SENT", "INVITATION_EXPIRED"}:
            filters.extend(
                [
                    Membership.is_active.is_(True),
                    or_(User.is_active.is_(False), Membership.activated_at.is_(None)),
                ]
            )
        elif member_status == "DEACTIVATED":
            filters.append(Membership.is_active.is_(False))
        base = (
            select(User, Membership).join(Membership, Membership.user_id == User.id).where(*filters)
        )
        total = await session.scalar(
            select(func.count()).select_from(base.order_by(None).subquery())
        )
        rows = (
            (
                await session.execute(
                    base.order_by(func.lower(User.display_name), User.id)
                    .limit(pagination.limit)
                    .offset(pagination.offset)
                )
            ).tuples()
        ).all()
        items = await _member_responses(session, principal.organization_id, list(rows))
    return AdminMemberListResponse(
        items=items,
        total=int(total or 0),
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get("/members/{user_id}", response_model=AdminMemberResponse)
async def get_member(user_id: UUID, principal: CurrentPrincipal) -> AdminMemberResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        user, membership = await _load_member(session, principal.organization_id, user_id)
        return await _single_member_response(session, principal.organization_id, user, membership)


@router.post("/members", response_model=ProvisionMemberResponse, status_code=201)
async def provision_member(
    payload: ProvisionMemberRequest,
    principal: CurrentPrincipal,
    request: Request,
    background_tasks: BackgroundTasks,
    response: Response,
) -> ProvisionMemberResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    await enforce_sensitive_action_rate_limit(
        request, scope="member-invitation", subject=str(principal.user_id)
    )
    activation_token: str | None = None
    activation_expires_at: datetime | None = None
    activation_token_id: UUID | None = None
    organization: Organization | None = None
    now = datetime.now(UTC)
    async with db_session(principal.organization_id) as session:
        organization = await session.scalar(
            select(Organization).where(Organization.id == principal.organization_id)
        )
        if organization is None:
            raise NotFoundError()
        user = await session.scalar(select(User).where(User.email == payload.email))
        if user is not None:
            existing = await session.scalar(
                select(Membership).where(
                    Membership.organization_id == principal.organization_id,
                    Membership.user_id == user.id,
                )
            )
            if existing is not None or not user.is_active:
                raise ConflictError("Člena s tímto e-mailem nelze založit.")
            membership = Membership(
                organization_id=principal.organization_id,
                user_id=user.id,
                role=payload.role,
                is_active=True,
                activated_at=now,
            )
            session.add(membership)
        else:
            user = User(
                email=payload.email,
                display_name=payload.display_name,
                password_hash=hash_password(new_session_token()),
                is_active=False,
                deactivated_at=now,
            )
            session.add(user)
            await session.flush()
            membership = Membership(
                organization_id=principal.organization_id,
                user_id=user.id,
                role=payload.role,
                is_active=True,
            )
            session.add(membership)
            await session.flush()
            (
                activation_token,
                activation_expires_at,
                activation_token_id,
            ) = await _issue_activation_token(
                session,
                organization_id=principal.organization_id,
                user_id=user.id,
                actor_user_id=principal.user_id,
            )
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="member.provisioned",
                resource_type="membership",
                resource_id=str(user.id),
                event_metadata={
                    "role": payload.role,
                    "activation_required": activation_token is not None,
                },
            )
        )
        await session.flush()
        member = await _single_member_response(session, principal.organization_id, user, membership)
    if (
        activation_token is not None
        and activation_token_id is not None
        and organization is not None
    ):
        background_tasks.add_task(
            deliver_invitation,
            organization_id=organization.id,
            organization_name=organization.name,
            organization_slug=organization.slug,
            token_id=activation_token_id,
            raw_token=activation_token,
            recipient=user.email,
        )
    response.headers["Cache-Control"] = "no-store"
    return ProvisionMemberResponse(
        member=member,
        activation_token=(
            activation_token
            if get_settings().email_dev_token_preview and not get_settings().is_production
            else None
        ),
        activation_expires_at=activation_expires_at,
    )


@router.post("/members/{user_id}/activation", response_model=ProvisionMemberResponse)
async def reissue_activation(
    user_id: UUID,
    request: Request,
    principal: CurrentPrincipal,
    background_tasks: BackgroundTasks,
    response: Response,
) -> ProvisionMemberResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    await enforce_sensitive_action_rate_limit(
        request, scope="member-invitation", subject=str(principal.user_id)
    )
    organization: Organization | None = None
    async with db_session(principal.organization_id) as session:
        organization = await session.scalar(
            select(Organization).where(Organization.id == principal.organization_id)
        )
        if organization is None:
            raise NotFoundError()
        user, membership = await _load_member(session, principal.organization_id, user_id)
        _assert_manageable(principal, membership)
        if user.is_active and membership.activated_at is not None:
            raise ConflictError("Aktivaci lze obnovit pouze u neaktivovaného účtu.")
        raw_token, expires_at, token_id = await _issue_activation_token(
            session,
            organization_id=principal.organization_id,
            user_id=user.id,
            actor_user_id=principal.user_id,
        )
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="member.activation_reissued",
                resource_type="membership",
                resource_id=str(user.id),
                event_metadata={},
            )
        )
        member = await _single_member_response(session, principal.organization_id, user, membership)
    background_tasks.add_task(
        deliver_invitation,
        organization_id=organization.id,
        organization_name=organization.name,
        organization_slug=organization.slug,
        token_id=token_id,
        raw_token=raw_token,
        recipient=user.email,
    )
    response.headers["Cache-Control"] = "no-store"
    return ProvisionMemberResponse(
        member=member,
        activation_token=(
            raw_token
            if get_settings().email_dev_token_preview and not get_settings().is_production
            else None
        ),
        activation_expires_at=expires_at,
    )


@router.delete("/members/{user_id}/activation", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_activation(
    user_id: UUID,
    request: Request,
    principal: CurrentPrincipal,
    response: Response,
) -> Response:
    require_role(principal, {"SCHOOL_ADMIN"})
    await enforce_sensitive_action_rate_limit(
        request, scope="member-invitation", subject=str(principal.user_id)
    )
    now = datetime.now(UTC)
    async with db_session(principal.organization_id) as session:
        user, membership = await _load_member(session, principal.organization_id, user_id)
        _assert_manageable(principal, membership)
        if user.is_active and membership.activated_at is not None:
            raise ConflictError("Aktivní účet nemá pozvánku k odvolání.")
        result = await session.execute(
            update(MemberActivationToken)
            .where(
                MemberActivationToken.organization_id == principal.organization_id,
                MemberActivationToken.user_id == user_id,
                MemberActivationToken.used_at.is_(None),
                MemberActivationToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        if not result.rowcount:
            raise ConflictError("Neexistuje aktivní pozvánka k odvolání.")
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="member.invitation_revoked",
                resource_type="membership",
                resource_id=str(user_id),
                event_metadata={},
            )
        )
    response.headers["Cache-Control"] = "no-store"
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.patch("/members/{user_id}/role", response_model=AdminMemberResponse)
async def update_member_role(
    user_id: UUID, payload: UpdateRoleRequest, principal: CurrentPrincipal
) -> AdminMemberResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    now = datetime.now(UTC)
    async with db_session(principal.organization_id) as session:
        user, membership = await _load_member(session, principal.organization_id, user_id)
        _assert_manageable(principal, membership)
        previous = membership.role
        if previous != payload.role:
            student_links, teacher_links = await _clear_class_access(
                session, principal.organization_id, user_id
            )
            membership.role = payload.role
            revoked = await _revoke_member_sessions(
                session, principal.organization_id, user_id, now
            )
            session.add(
                AuditLog(
                    organization_id=principal.organization_id,
                    actor_user_id=principal.user_id,
                    action="member.role_changed",
                    resource_type="membership",
                    resource_id=str(user_id),
                    event_metadata={
                        "from": previous,
                        "to": payload.role,
                        "sessions_revoked": revoked,
                        "class_links_removed": student_links + teacher_links,
                    },
                )
            )
        return await _single_member_response(session, principal.organization_id, user, membership)


async def _deactivate(
    session: AsyncSession, principal: CurrentPrincipal, user: User, membership: Membership
) -> tuple[int, int]:
    _assert_manageable(principal, membership)
    if not membership.is_active:
        raise ConflictError("Člen je již deaktivovaný.")
    now = datetime.now(UTC)
    membership.is_active = False
    membership.deactivated_at = now
    student_links, teacher_links = await _clear_class_access(
        session, principal.organization_id, user.id
    )
    revoked = await _revoke_member_sessions(session, principal.organization_id, user.id, now)
    return revoked, student_links + teacher_links


async def _reactivate(
    session: AsyncSession, principal: CurrentPrincipal, membership: Membership
) -> None:
    _assert_manageable(principal, membership)
    if membership.is_active:
        raise ConflictError("Člen je již aktivní.")
    membership.is_active = True
    membership.deactivated_at = None


@router.post("/members/{user_id}/deactivate", response_model=AdminMemberResponse)
async def deactivate_member(user_id: UUID, principal: CurrentPrincipal) -> AdminMemberResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        user, membership = await _load_member(session, principal.organization_id, user_id)
        revoked, removed = await _deactivate(session, principal, user, membership)
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="member.deactivated",
                resource_type="membership",
                resource_id=str(user_id),
                event_metadata={"sessions_revoked": revoked, "class_links_removed": removed},
            )
        )
        return await _single_member_response(session, principal.organization_id, user, membership)


@router.post("/members/{user_id}/reactivate", response_model=AdminMemberResponse)
async def reactivate_member(user_id: UUID, principal: CurrentPrincipal) -> AdminMemberResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        user, membership = await _load_member(session, principal.organization_id, user_id)
        await _reactivate(session, principal, membership)
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="member.reactivated",
                resource_type="membership",
                resource_id=str(user_id),
                event_metadata={"class_access_restored": False},
            )
        )
        return await _single_member_response(session, principal.organization_id, user, membership)


@router.post("/members/{user_id}/revoke-sessions", response_model=BulkResult)
async def revoke_member_sessions(user_id: UUID, principal: CurrentPrincipal) -> BulkResult:
    require_role(principal, {"SCHOOL_ADMIN"})
    now = datetime.now(UTC)
    async with db_session(principal.organization_id) as session:
        _, membership = await _load_member(session, principal.organization_id, user_id)
        _assert_manageable(principal, membership)
        revoked = await _revoke_member_sessions(session, principal.organization_id, user_id, now)
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="member.sessions_revoked",
                resource_type="membership",
                resource_id=str(user_id),
                event_metadata={"sessions_revoked": revoked},
            )
        )
    return BulkResult(action="REVOKE_SESSIONS", affected_count=revoked)


@router.post("/members/bulk", response_model=BulkResult)
async def bulk_members(payload: BulkMemberRequest, principal: CurrentPrincipal) -> BulkResult:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        rows = (
            (
                await session.execute(
                    select(User, Membership)
                    .join(Membership, Membership.user_id == User.id)
                    .where(
                        Membership.organization_id == principal.organization_id,
                        Membership.user_id.in_(payload.user_ids),
                    )
                )
            ).tuples()
        ).all()
        if len(rows) != len(payload.user_ids):
            raise NotFoundError()
        by_id = {user.id: (user, membership) for user, membership in rows}
        for user_id in payload.user_ids:
            user, membership = by_id[user_id]
            if payload.action == "DEACTIVATE":
                await _deactivate(session, principal, user, membership)
            else:
                await _reactivate(session, principal, membership)
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action=f"member.bulk_{payload.action.lower()}",
                resource_type="membership",
                event_metadata={"affected_count": len(payload.user_ids)},
            )
        )
    return BulkResult(action=payload.action, affected_count=len(payload.user_ids))


@router.get("/audit", response_model=list[AuditEventResponse])
async def list_audit_events(
    principal: CurrentPrincipal, pagination: PaginationParams
) -> list[AuditEventResponse]:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        events = (
            await session.scalars(
                select(AuditLog)
                .where(AuditLog.organization_id == principal.organization_id)
                .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                .limit(pagination.limit)
                .offset(pagination.offset)
            )
        ).all()
    return [
        AuditEventResponse(
            id=event.id,
            actor_user_id=event.actor_user_id,
            action=event.action,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            metadata=event.event_metadata,
            created_at=event.created_at,
        )
        for event in events
    ]
