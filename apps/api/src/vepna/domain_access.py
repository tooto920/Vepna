"""Shared tenant and object access queries for the learning domain."""

from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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
    session: AsyncSession, principal: SessionPrincipal, class_id: UUID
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
    elif principal.role == "STUDENT":
        statement = statement.join(
            ClassMembership,
            (ClassMembership.organization_id == SchoolClass.organization_id)
            & (ClassMembership.class_id == SchoolClass.id),
        ).where(ClassMembership.student_user_id == principal.user_id)
    elif principal.role != "SCHOOL_ADMIN":
        return None
    return cast(SchoolClass | None, await session.scalar(statement))


async def load_course(
    session: AsyncSession, principal: SessionPrincipal, course_id: UUID
) -> Course | None:
    if principal.role not in {"STUDENT", "TEACHER", "SCHOOL_ADMIN"}:
        return None
    return cast(
        Course | None,
        await session.scalar(
            select(Course).where(
                Course.organization_id == principal.organization_id,
                Course.id == course_id,
                Course.status != "ARCHIVED",
            )
        ),
    )


async def load_lesson(
    session: AsyncSession, principal: SessionPrincipal, lesson_id: UUID
) -> Lesson | None:
    if principal.role not in {"STUDENT", "TEACHER", "SCHOOL_ADMIN"}:
        return None
    return cast(
        Lesson | None,
        await session.scalar(
            select(Lesson).where(
                Lesson.organization_id == principal.organization_id,
                Lesson.id == lesson_id,
            )
        ),
    )


async def load_assignment(
    session: AsyncSession,
    principal: SessionPrincipal,
    assignment_id: UUID,
    *,
    for_update: bool = False,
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
    elif principal.role == "STUDENT":
        statement = statement.join(
            ClassMembership,
            (ClassMembership.organization_id == Assignment.organization_id)
            & (ClassMembership.class_id == Assignment.class_id),
        ).where(ClassMembership.student_user_id == principal.user_id)
    elif principal.role != "SCHOOL_ADMIN":
        return None
    if for_update:
        statement = statement.with_for_update()
    return cast(Assignment | None, await session.scalar(statement))
