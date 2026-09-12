"""School class and roster endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, func, select, true

from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.domain_access import load_class
from vepna.errors import ConflictError, NotFoundError
from vepna.models import (
    AuditLog,
    ClassMembership,
    Membership,
    SchoolClass,
    TeacherClassAssignment,
    User,
)
from vepna.pagination import PaginationParams
from vepna.policy import require_role

router = APIRouter(prefix="/classes", tags=["classes"])


class CreateClassRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    academic_year: str = Field(pattern=r"^\d{4}/\d{4}$")
    student_user_ids: list[UUID] = Field(default_factory=list, max_length=100)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class AddStudentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID


class AddTeacherRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    can_edit: bool = True


class BulkClassMembersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["ADD", "REMOVE"]
    role: Literal["STUDENT", "TEACHER"]
    user_ids: list[UUID] = Field(min_length=1, max_length=50)
    can_edit: bool = True

    @field_validator("user_ids")
    @classmethod
    def reject_duplicate_ids(cls, value: list[UUID]) -> list[UUID]:
        if len(value) != len(set(value)):
            raise ValueError("user_ids must not contain duplicates")
        return value


class BulkClassMembersResponse(BaseModel):
    action: str
    role: str
    affected_count: int


class ClassResponse(BaseModel):
    id: UUID
    name: str
    academic_year: str
    student_count: int


class StudentResponse(BaseModel):
    id: UUID
    email: str
    display_name: str


class TeacherResponse(StudentResponse):
    can_edit: bool


async def _student_count(class_id: UUID, organization_id: UUID) -> int:
    async with db_session(organization_id) as session:
        count = await session.scalar(
            select(func.count())
            .select_from(ClassMembership)
            .where(
                ClassMembership.organization_id == organization_id,
                ClassMembership.class_id == class_id,
            )
        )
    return int(count or 0)


@router.get("", response_model=list[ClassResponse])
async def list_classes(
    principal: CurrentPrincipal, pagination: PaginationParams
) -> list[ClassResponse]:
    require_role(principal, {"STUDENT", "TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        statement = select(SchoolClass).where(
            SchoolClass.organization_id == principal.organization_id,
            SchoolClass.archived_at.is_(None),
        )
        if principal.role == "TEACHER":
            statement = statement.join(
                TeacherClassAssignment,
                (TeacherClassAssignment.organization_id == SchoolClass.organization_id)
                & (TeacherClassAssignment.class_id == SchoolClass.id),
            ).where(TeacherClassAssignment.teacher_user_id == principal.user_id)
        elif principal.role == "STUDENT":
            statement = statement.join(
                ClassMembership,
                (ClassMembership.organization_id == SchoolClass.organization_id)
                & (ClassMembership.class_id == SchoolClass.id),
            ).where(ClassMembership.student_user_id == principal.user_id)
        student_count = (
            select(func.count(ClassMembership.student_user_id))
            .where(
                ClassMembership.organization_id == SchoolClass.organization_id,
                ClassMembership.class_id == SchoolClass.id,
            )
            .correlate(SchoolClass)
            .scalar_subquery()
        )
        rows = (
            (
                await session.execute(
                    statement.add_columns(student_count)
                    .order_by(SchoolClass.name, SchoolClass.id)
                    .limit(pagination.limit)
                    .offset(pagination.offset)
                )
            )
            .unique()
            .all()
        )

    return [
        ClassResponse(
            id=school_class.id,
            name=school_class.name,
            academic_year=school_class.academic_year,
            student_count=int(count or 0),
        )
        for school_class, count in rows
    ]


@router.post("", response_model=ClassResponse, status_code=201)
async def create_class(payload: CreateClassRequest, principal: CurrentPrincipal) -> ClassResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        duplicate = await session.scalar(
            select(SchoolClass).where(
                SchoolClass.organization_id == principal.organization_id,
                SchoolClass.name == payload.name.strip(),
                SchoolClass.academic_year == payload.academic_year,
                SchoolClass.archived_at.is_(None),
            )
        )
        if duplicate is not None:
            raise ConflictError("Třída s tímto názvem již existuje.")

        requested_ids = set(payload.student_user_ids)
        students = (
            await session.scalars(
                select(User)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    User.id.in_(requested_ids) if requested_ids else true(),
                    User.is_active.is_(True),
                    Membership.organization_id == principal.organization_id,
                    Membership.role == "STUDENT",
                    Membership.is_active.is_(True),
                )
            )
        ).all()
        found_ids = {student.id for student in students}
        if found_ids != requested_ids:
            raise NotFoundError()

        school_class = SchoolClass(
            organization_id=principal.organization_id,
            name=payload.name.strip(),
            academic_year=payload.academic_year,
            created_by_user_id=principal.user_id,
        )
        session.add(school_class)
        await session.flush()
        for student in students:
            session.add(
                ClassMembership(
                    organization_id=principal.organization_id,
                    class_id=school_class.id,
                    student_user_id=student.id,
                )
            )
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="class.create",
                resource_type="class",
                resource_id=str(school_class.id),
                event_metadata={"student_count": len(students)},
            )
        )
        class_id = school_class.id

    return ClassResponse(
        id=class_id,
        name=payload.name.strip(),
        academic_year=payload.academic_year,
        student_count=len(students),
    )


@router.get("/{class_id}", response_model=ClassResponse)
async def get_class(class_id: UUID, principal: CurrentPrincipal) -> ClassResponse:
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
    if school_class is None:
        raise NotFoundError()
    return ClassResponse(
        id=school_class.id,
        name=school_class.name,
        academic_year=school_class.academic_year,
        student_count=await _student_count(class_id, principal.organization_id),
    )


@router.get("/{class_id}/students", response_model=list[StudentResponse])
async def list_students(
    class_id: UUID, principal: CurrentPrincipal, pagination: PaginationParams
) -> list[StudentResponse]:
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        statement = (
            select(User)
            .join(ClassMembership, ClassMembership.student_user_id == User.id)
            .where(
                ClassMembership.organization_id == principal.organization_id,
                ClassMembership.class_id == class_id,
                User.is_active.is_(True),
            )
            .order_by(User.display_name, User.id)
        )
        if principal.role == "STUDENT":
            statement = statement.where(User.id == principal.user_id)
        statement = statement.limit(pagination.limit).offset(pagination.offset)
        students = (await session.scalars(statement)).all()
    return [
        StudentResponse(id=student.id, email=student.email, display_name=student.display_name)
        for student in students
    ]


@router.post("/{class_id}/students", response_model=StudentResponse, status_code=201)
async def add_student(
    class_id: UUID, payload: AddStudentRequest, principal: CurrentPrincipal
) -> StudentResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        student = await session.scalar(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                User.id == payload.user_id,
                User.is_active.is_(True),
                Membership.organization_id == principal.organization_id,
                Membership.role == "STUDENT",
                Membership.is_active.is_(True),
                Membership.activated_at.is_not(None),
            )
        )
        if student is None:
            raise NotFoundError()
        existing = await session.scalar(
            select(ClassMembership).where(
                ClassMembership.organization_id == principal.organization_id,
                ClassMembership.class_id == class_id,
                ClassMembership.student_user_id == payload.user_id,
            )
        )
        if existing is not None:
            raise ConflictError("Žák je již ve třídě.")
        session.add(
            ClassMembership(
                organization_id=principal.organization_id,
                class_id=class_id,
                student_user_id=payload.user_id,
            )
        )
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="class.student_add",
                resource_type="class_membership",
                resource_id=str(payload.user_id),
                event_metadata={"class_id": str(class_id)},
            )
        )
    return StudentResponse(id=student.id, email=student.email, display_name=student.display_name)


@router.post("/{class_id}/teachers", response_model=TeacherResponse, status_code=201)
async def add_teacher(
    class_id: UUID, payload: AddTeacherRequest, principal: CurrentPrincipal
) -> TeacherResponse:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        teacher = await session.scalar(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(
                User.id == payload.user_id,
                User.is_active.is_(True),
                Membership.organization_id == principal.organization_id,
                Membership.role == "TEACHER",
                Membership.is_active.is_(True),
                Membership.activated_at.is_not(None),
            )
        )
        if teacher is None:
            raise NotFoundError()
        existing = await session.scalar(
            select(TeacherClassAssignment).where(
                TeacherClassAssignment.organization_id == principal.organization_id,
                TeacherClassAssignment.class_id == class_id,
                TeacherClassAssignment.teacher_user_id == payload.user_id,
            )
        )
        if existing is not None:
            raise ConflictError("Učitel je již ke třídě přiřazen.")
        session.add(
            TeacherClassAssignment(
                organization_id=principal.organization_id,
                class_id=class_id,
                teacher_user_id=payload.user_id,
                can_edit=payload.can_edit,
            )
        )
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="class.teacher_add",
                resource_type="teacher_class_assignment",
                resource_id=str(payload.user_id),
                event_metadata={"class_id": str(class_id), "can_edit": payload.can_edit},
            )
        )
    return TeacherResponse(
        id=teacher.id,
        email=teacher.email,
        display_name=teacher.display_name,
        can_edit=payload.can_edit,
    )


@router.delete("/{class_id}/students/{user_id}", status_code=204)
async def remove_student(class_id: UUID, user_id: UUID, principal: CurrentPrincipal) -> None:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        await load_class(session, principal, class_id)
        result = await session.execute(
            delete(ClassMembership).where(
                ClassMembership.organization_id == principal.organization_id,
                ClassMembership.class_id == class_id,
                ClassMembership.student_user_id == user_id,
            )
        )
        if not result.rowcount:
            raise NotFoundError()
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="class.student_remove",
                resource_type="class_membership",
                resource_id=str(user_id),
                event_metadata={"class_id": str(class_id)},
            )
        )


@router.delete("/{class_id}/teachers/{user_id}", status_code=204)
async def remove_teacher(class_id: UUID, user_id: UUID, principal: CurrentPrincipal) -> None:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        await load_class(session, principal, class_id)
        result = await session.execute(
            delete(TeacherClassAssignment).where(
                TeacherClassAssignment.organization_id == principal.organization_id,
                TeacherClassAssignment.class_id == class_id,
                TeacherClassAssignment.teacher_user_id == user_id,
            )
        )
        if not result.rowcount:
            raise NotFoundError()
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="class.teacher_remove",
                resource_type="teacher_class_assignment",
                resource_id=str(user_id),
                event_metadata={"class_id": str(class_id)},
            )
        )


@router.post("/{class_id}/members/bulk", response_model=BulkClassMembersResponse)
async def bulk_class_members(
    class_id: UUID,
    payload: BulkClassMembersRequest,
    principal: CurrentPrincipal,
) -> BulkClassMembersResponse:
    """Apply one bounded roster change transactionally; mixed-tenant IDs fail closed."""
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        await load_class(session, principal, class_id)
        users = (
            await session.scalars(
                select(User)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    User.id.in_(payload.user_ids),
                    User.is_active.is_(True),
                    Membership.organization_id == principal.organization_id,
                    Membership.role == payload.role,
                    Membership.is_active.is_(True),
                    Membership.activated_at.is_not(None),
                )
            )
        ).all()
        if {user.id for user in users} != set(payload.user_ids):
            raise NotFoundError()

        if payload.role == "STUDENT":
            existing = set(
                (
                    await session.scalars(
                        select(ClassMembership.student_user_id).where(
                            ClassMembership.organization_id == principal.organization_id,
                            ClassMembership.class_id == class_id,
                            ClassMembership.student_user_id.in_(payload.user_ids),
                        )
                    )
                ).all()
            )
            if payload.action == "ADD":
                if existing:
                    raise ConflictError("Některý žák je již ve třídě.")
                for user_id in payload.user_ids:
                    session.add(
                        ClassMembership(
                            organization_id=principal.organization_id,
                            class_id=class_id,
                            student_user_id=user_id,
                        )
                    )
            else:
                if existing != set(payload.user_ids):
                    raise NotFoundError()
                await session.execute(
                    delete(ClassMembership).where(
                        ClassMembership.organization_id == principal.organization_id,
                        ClassMembership.class_id == class_id,
                        ClassMembership.student_user_id.in_(payload.user_ids),
                    )
                )
        else:
            existing = set(
                (
                    await session.scalars(
                        select(TeacherClassAssignment.teacher_user_id).where(
                            TeacherClassAssignment.organization_id == principal.organization_id,
                            TeacherClassAssignment.class_id == class_id,
                            TeacherClassAssignment.teacher_user_id.in_(payload.user_ids),
                        )
                    )
                ).all()
            )
            if payload.action == "ADD":
                if existing:
                    raise ConflictError("Některý učitel je již ke třídě přiřazen.")
                for user_id in payload.user_ids:
                    session.add(
                        TeacherClassAssignment(
                            organization_id=principal.organization_id,
                            class_id=class_id,
                            teacher_user_id=user_id,
                            can_edit=payload.can_edit,
                        )
                    )
            else:
                if existing != set(payload.user_ids):
                    raise NotFoundError()
                await session.execute(
                    delete(TeacherClassAssignment).where(
                        TeacherClassAssignment.organization_id == principal.organization_id,
                        TeacherClassAssignment.class_id == class_id,
                        TeacherClassAssignment.teacher_user_id.in_(payload.user_ids),
                    )
                )
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action=f"class.members_bulk_{payload.action.lower()}",
                resource_type="class",
                resource_id=str(class_id),
                event_metadata={"role": payload.role, "affected_count": len(payload.user_ids)},
            )
        )
    return BulkClassMembersResponse(
        action=payload.action, role=payload.role, affected_count=len(payload.user_ids)
    )


@router.get("/{class_id}/teachers", response_model=list[TeacherResponse])
async def list_teachers(
    class_id: UUID, principal: CurrentPrincipal, pagination: PaginationParams
) -> list[TeacherResponse]:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        rows = (
            await session.execute(
                select(User, TeacherClassAssignment)
                .join(
                    TeacherClassAssignment,
                    TeacherClassAssignment.teacher_user_id == User.id,
                )
                .where(
                    TeacherClassAssignment.organization_id == principal.organization_id,
                    TeacherClassAssignment.class_id == class_id,
                    User.is_active.is_(True),
                )
                .order_by(User.display_name, User.id)
                .limit(pagination.limit)
                .offset(pagination.offset)
            )
        ).all()
    return [
        TeacherResponse(
            id=teacher.id,
            email=teacher.email,
            display_name=teacher.display_name,
            can_edit=assignment.can_edit,
        )
        for teacher, assignment in rows
    ]
