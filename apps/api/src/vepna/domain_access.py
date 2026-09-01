"""Shared tenant and object access queries for the learning domain."""

from typing import cast
from uuid import UUID

from sqlalchemy import false, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from vepna.auth import SessionPrincipal
from vepna.models import (
    Assignment,
    ClassMembership,
    Course,
    Lesson,
    SchoolClass,
    TeacherClassAssignment,
)


async def load_class(
    session: AsyncSession,
    principal: SessionPrincipal,
    class_id: UUID,
    *,
    require_edit: bool = False,
) -> SchoolClass | None:
    """Load only classes the actor can see; RLS supplies the tenant boundary."""
    statement = select(SchoolClass).where(
        SchoolClass.organization_id == principal.organization_id,
        SchoolClass.id == class_id,
        SchoolClass.archived_at.is_(None),
    )
    if principal.role == "TEACHER":
        statement = statement.join(
            TeacherClassAssignment,
            (TeacherClassAssignment.organization_id == SchoolClass.organization_id)
            & (TeacherClassAssignment.class_id == SchoolClass.id),
        ).where(TeacherClassAssignment.teacher_user_id == principal.user_id)
        if require_edit:
            statement = statement.where(TeacherClassAssignment.can_edit.is_(True))
    elif principal.role == "STUDENT":
        statement = statement.join(
            ClassMembership,
            (ClassMembership.organization_id == SchoolClass.organization_id)
            & (ClassMembership.class_id == SchoolClass.id),
        ).where(ClassMembership.student_user_id == principal.user_id)
    elif principal.role != "SCHOOL_ADMIN":
        return None
    return cast(SchoolClass | None, await session.scalar(statement))


def course_access_predicate(principal: SessionPrincipal) -> ColumnElement[bool]:
    """Return the object-aware predicate for courses visible to the actor."""
    if principal.role == "SCHOOL_ADMIN":
        return true()
    if principal.role == "TEACHER":
        assigned_course_ids = (
            select(Lesson.course_id)
            .join(
                Assignment,
                (Assignment.organization_id == Lesson.organization_id)
                & (Assignment.lesson_id == Lesson.id),
            )
            .join(
                TeacherClassAssignment,
                (TeacherClassAssignment.organization_id == Assignment.organization_id)
                & (TeacherClassAssignment.class_id == Assignment.class_id),
            )
            .where(
                Lesson.organization_id == principal.organization_id,
                TeacherClassAssignment.teacher_user_id == principal.user_id,
            )
        )
        return or_(
            Course.created_by_user_id == principal.user_id,
            Course.id.in_(assigned_course_ids),
        )
    if principal.role == "STUDENT":
        assigned_course_ids = (
            select(Lesson.course_id)
            .join(
                Assignment,
                (Assignment.organization_id == Lesson.organization_id)
                & (Assignment.lesson_id == Lesson.id),
            )
            .join(
                ClassMembership,
                (ClassMembership.organization_id == Assignment.organization_id)
                & (ClassMembership.class_id == Assignment.class_id),
            )
            .where(
                Lesson.organization_id == principal.organization_id,
                Assignment.status == "PUBLISHED",
                ClassMembership.student_user_id == principal.user_id,
            )
        )
        return (Course.status == "PUBLISHED") & Course.id.in_(assigned_course_ids)
    return false()


async def load_course(
    session: AsyncSession,
    principal: SessionPrincipal,
    course_id: UUID,
    *,
    require_edit: bool = False,
) -> Course | None:
    if principal.role not in {"STUDENT", "TEACHER", "SCHOOL_ADMIN"}:
        return None
    access = (
        Course.created_by_user_id == principal.user_id
        if require_edit and principal.role == "TEACHER"
        else course_access_predicate(principal)
    )
    return cast(
        Course | None,
        await session.scalar(
            select(Course).where(
                Course.organization_id == principal.organization_id,
                Course.id == course_id,
                Course.status != "ARCHIVED",
                access,
            )
        ),
    )


async def load_lesson(
    session: AsyncSession,
    principal: SessionPrincipal,
    lesson_id: UUID,
    *,
    require_edit: bool = False,
) -> Lesson | None:
    if principal.role not in {"STUDENT", "TEACHER", "SCHOOL_ADMIN"}:
        return None
    lesson = cast(
        Lesson | None,
        await session.scalar(
            select(Lesson).where(
                Lesson.organization_id == principal.organization_id,
                Lesson.id == lesson_id,
            )
        ),
    )
    if lesson is None:
        return None
    course = await load_course(
        session,
        principal,
        lesson.course_id,
        require_edit=require_edit,
    )
    return lesson if course is not None else None


async def load_assignment(
    session: AsyncSession,
    principal: SessionPrincipal,
    assignment_id: UUID,
    *,
    for_update: bool = False,
    require_edit: bool = False,
) -> Assignment | None:
    """Load an assignment only through an authorized class relationship."""
    statement = select(Assignment).where(
        Assignment.organization_id == principal.organization_id,
        Assignment.id == assignment_id,
    )
    if principal.role == "TEACHER":
        statement = statement.join(
            TeacherClassAssignment,
            (TeacherClassAssignment.organization_id == Assignment.organization_id)
            & (TeacherClassAssignment.class_id == Assignment.class_id),
        ).where(TeacherClassAssignment.teacher_user_id == principal.user_id)
        if require_edit:
            statement = statement.where(TeacherClassAssignment.can_edit.is_(True))
    elif principal.role == "STUDENT":
        statement = statement.join(
            ClassMembership,
            (ClassMembership.organization_id == Assignment.organization_id)
            & (ClassMembership.class_id == Assignment.class_id),
        ).where(
            ClassMembership.student_user_id == principal.user_id,
            Assignment.status == "PUBLISHED",
        )
    elif principal.role != "SCHOOL_ADMIN":
        return None
    if for_update:
        statement = statement.with_for_update()
    return cast(Assignment | None, await session.scalar(statement))
