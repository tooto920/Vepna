"""Idempotently provision a safe local development organization.

This script requires an explicit ``VEPNA_DEV_SEED_PASSWORD`` and refuses to
run in production. It uses the migration connection because initial tenant
membership rows are RLS-protected and must be created before app context
exists.
"""

from __future__ import annotations

import asyncio
import os

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from vepna.auth import hash_password, normalize_email
from vepna.models import (
    Assignment,
    ClassMembership,
    Course,
    Lesson,
    Membership,
    Organization,
    SchoolClass,
    TeacherClassAssignment,
    User,
)


def _required_seed_password() -> str:
    if os.environ.get("VEPNA_ENVIRONMENT", "dev") in {"production", "staging"}:
        raise RuntimeError("Development seed is disabled outside dev/test")
    password = os.environ.get("VEPNA_DEV_SEED_PASSWORD", "")
    if len(password) < 12 or len(password) > 1024:
        raise RuntimeError("Set VEPNA_DEV_SEED_PASSWORD to a 12-1024 character value")
    return password


async def _one_or_create_user(session, email: str, display_name: str, password_hash: str) -> User:
    normalized = normalize_email(email)
    user = await session.scalar(select(User).where(User.email == normalized))
    if user is None:
        user = User(
            email=normalized,
            password_hash=password_hash,
            display_name=display_name,
            is_active=True,
        )
        session.add(user)
        await session.flush()
    return user


async def _ensure_membership(session, organization_id, user_id, role: str) -> None:
    membership = await session.scalar(
        select(Membership).where(
            Membership.organization_id == organization_id,
            Membership.user_id == user_id,
        )
    )
    if membership is None:
        session.add(
            Membership(
                organization_id=organization_id,
                user_id=user_id,
                role=role,
                is_active=True,
            )
        )
    elif membership.role != role or not membership.is_active:
        membership.role = role
        membership.is_active = True


async def _ensure_class_student(session, organization_id, class_id, student_id) -> None:
    row = await session.scalar(
        select(ClassMembership).where(
            ClassMembership.organization_id == organization_id,
            ClassMembership.class_id == class_id,
            ClassMembership.student_user_id == student_id,
        )
    )
    if row is None:
        session.add(
            ClassMembership(
                organization_id=organization_id,
                class_id=class_id,
                student_user_id=student_id,
            )
        )


async def _ensure_teacher_assignment(session, organization_id, class_id, teacher_id) -> None:
    row = await session.scalar(
        select(TeacherClassAssignment).where(
            TeacherClassAssignment.organization_id == organization_id,
            TeacherClassAssignment.class_id == class_id,
            TeacherClassAssignment.teacher_user_id == teacher_id,
        )
    )
    if row is None:
        session.add(
            TeacherClassAssignment(
                organization_id=organization_id,
                class_id=class_id,
                teacher_user_id=teacher_id,
            )
        )


async def seed() -> None:
    password_hash = hash_password(_required_seed_password())
    database_url = os.environ.get("MIGRATE_DATABASE_URL")
    if not database_url or not database_url.startswith("postgresql+psycopg://"):
        raise RuntimeError("Set MIGRATE_DATABASE_URL to a postgresql+psycopg URL")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with maker() as session, session.begin():
            organization = await session.scalar(
                select(Organization).where(Organization.slug == "school-a")
            )
            if organization is None:
                organization = Organization(name="ZŠ Komenského", slug="school-a", status="ACTIVE")
                session.add(organization)
                await session.flush()
            await session.execute(
                text("SELECT set_config('app.org_id', :org_id, true)"),
                {"org_id": str(organization.id)},
            )

            admin = await _one_or_create_user(
                session, "admin@school-a.local", "Ing. Martin Dvořák", password_hash
            )
            teacher = await _one_or_create_user(
                session, "teacher@school-a.local", "Mgr. Petra Svobodová", password_hash
            )
            students = [
                await _one_or_create_user(
                    session, "student1@school-a.local", "Ana Krásná", password_hash
                ),
                await _one_or_create_user(
                    session, "student2@school-a.local", "Ben Nový", password_hash
                ),
            ]
            await _ensure_membership(session, organization.id, admin.id, "SCHOOL_ADMIN")
            await _ensure_membership(session, organization.id, teacher.id, "TEACHER")
            for student in students:
                await _ensure_membership(session, organization.id, student.id, "STUDENT")

            school_class = await session.scalar(
                select(SchoolClass).where(
                    SchoolClass.organization_id == organization.id,
                    SchoolClass.name == "8.B",
                    SchoolClass.academic_year == "2026/2027",
                )
            )
            if school_class is None:
                school_class = SchoolClass(
                    organization_id=organization.id,
                    name="8.B",
                    academic_year="2026/2027",
                    created_by_user_id=admin.id,
                )
                session.add(school_class)
                await session.flush()
            for student in students:
                await _ensure_class_student(session, organization.id, school_class.id, student.id)
            await _ensure_teacher_assignment(session, organization.id, school_class.id, teacher.id)

            course = await session.scalar(
                select(Course).where(
                    Course.organization_id == organization.id,
                    Course.title == "Python základy",
                )
            )
            if course is None:
                course = Course(
                    organization_id=organization.id,
                    title="Python základy",
                    description="První kroky v programování.",
                    status="PUBLISHED",
                    created_by_user_id=teacher.id,
                )
                session.add(course)
                await session.flush()

            lesson = await session.scalar(
                select(Lesson).where(
                    Lesson.organization_id == organization.id,
                    Lesson.course_id == course.id,
                    Lesson.position == 1,
                )
            )
            if lesson is None:
                lesson = Lesson(
                    organization_id=organization.id,
                    course_id=course.id,
                    position=1,
                    title="První výpis do konzole",
                    summary="Použij print() a vypiš pozdrav.",
                    content={
                        "blocks": [
                            {
                                "kind": "code",
                                "language": "python",
                                "code": "print('Ahoj, Vepna!')",
                            }
                        ]
                    },
                    estimated_minutes=10,
                )
                session.add(lesson)
                await session.flush()

            assignment = await session.scalar(
                select(Assignment).where(
                    Assignment.organization_id == organization.id,
                    Assignment.class_id == school_class.id,
                    Assignment.lesson_id == lesson.id,
                    Assignment.title == "První výpis do konzole",
                )
            )
            if assignment is None:
                session.add(
                    Assignment(
                        organization_id=organization.id,
                        class_id=school_class.id,
                        lesson_id=lesson.id,
                        title="První výpis do konzole",
                        instructions="Napiš program, který vypíše přesně Ahoj, Vepna!",
                        created_by_user_id=teacher.id,
                    )
                )
        print(
            "Seeded school-a with admin, teacher, two students, one class, lesson and assignment."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
