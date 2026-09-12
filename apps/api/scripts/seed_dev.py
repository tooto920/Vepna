"""Idempotently provision the fictional local Vepna demonstration school.

The script requires an explicit ``VEPNA_DEV_SEED_PASSWORD`` and refuses to
run outside development/test. It uses the migration connection because the
initial tenant rows must be created before a runtime RLS context exists.
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from vepna.auth import hash_password, normalize_email
from vepna.models import (
    Assignment,
    ClassMembership,
    Course,
    Lesson,
    Membership,
    Organization,
    PlatformOperator,
    PlatformUserControl,
    SchoolClass,
    Submission,
    TeacherClassAssignment,
    User,
)

ORGANIZATION_SLUG = "vepna-demo"


def _required_seed_password() -> str:
    if os.environ.get("VEPNA_ENVIRONMENT", "dev") not in {"dev", "test"}:
        raise RuntimeError("Development seed is disabled outside dev/test")
    password = os.environ.get("VEPNA_DEV_SEED_PASSWORD", "")
    if len(password) < 12 or len(password) > 1024:
        raise RuntimeError("Set VEPNA_DEV_SEED_PASSWORD to a 12-1024 character value")
    return password


async def _upsert_user(
    session: AsyncSession,
    email: str,
    display_name: str,
    password_hash: str,
) -> User:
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
    else:
        # Re-seeding with a new explicitly supplied password must produce the
        # credentials the developer asked for, not silently keep stale ones.
        user.password_hash = password_hash
        user.display_name = display_name
        user.is_active = True
        user.deactivated_at = None
    return user


async def _ensure_membership(
    session: AsyncSession, organization_id: UUID, user_id: UUID, role: str
) -> None:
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
                activated_at=datetime.now(UTC),
            )
        )
    else:
        membership.role = role
        membership.is_active = True
        membership.activated_at = membership.activated_at or datetime.now(UTC)
        membership.deactivated_at = None


async def _ensure_class_student(
    session: AsyncSession, organization_id: UUID, class_id: UUID, student_id: UUID
) -> None:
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


async def _ensure_teacher_assignment(
    session: AsyncSession, organization_id: UUID, class_id: UUID, teacher_id: UUID
) -> None:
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
                can_edit=True,
            )
        )
    else:
        row.can_edit = True


async def seed() -> None:
    password_hash = hash_password(_required_seed_password())
    database_url = os.environ.get("MIGRATE_DATABASE_URL")
    if not database_url or not database_url.startswith("postgresql+psycopg://"):
        raise RuntimeError("Set MIGRATE_DATABASE_URL to a postgresql+psycopg URL")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC)
    try:
        async with maker() as session, session.begin():
            organization = await session.scalar(
                select(Organization).where(Organization.slug == ORGANIZATION_SLUG)
            )
            if organization is None:
                organization = Organization(
                    name="Vepna Demo Gymnázium",
                    slug=ORGANIZATION_SLUG,
                    status="ACTIVE",
                    settings={"locale": "cs-CZ", "demo": True},
                )
                session.add(organization)
                await session.flush()
            else:
                organization.name = "Vepna Demo Gymnázium"
                organization.status = "ACTIVE"
                organization.settings = {"locale": "cs-CZ", "demo": True}

            await session.execute(
                text("SELECT set_config('app.org_id', :org_id, true)"),
                {"org_id": str(organization.id)},
            )

            admin = await _upsert_user(
                session, "admin@demo.vepna.local", "Ing. Martin Dvořák", password_hash
            )
            teacher = await _upsert_user(
                session, "teacher@demo.vepna.local", "Mgr. Petra Svobodová", password_hash
            )
            students = [
                await _upsert_user(
                    session, "student@demo.vepna.local", "Eliška Novotná", password_hash
                ),
                await _upsert_user(
                    session, "student2@demo.vepna.local", "Adam Jelínek", password_hash
                ),
                await _upsert_user(
                    session, "student3@demo.vepna.local", "Tereza Horáková", password_hash
                ),
            ]
            await _ensure_membership(session, organization.id, admin.id, "SCHOOL_ADMIN")
            await _ensure_membership(session, organization.id, teacher.id, "TEACHER")
            for student in students:
                await _ensure_membership(session, organization.id, student.id, "STUDENT")
            await session.flush()

            # Development-only convenience: the demo admin also receives a
            # separate platform grant. School membership itself never implies
            # this privilege, and production provisioning remains out-of-band.
            operator = await session.scalar(
                select(PlatformOperator).where(PlatformOperator.user_id == admin.id)
            )
            if operator is None:
                session.add(
                    PlatformOperator(
                        user_id=admin.id,
                        is_active=True,
                        bootstrap_allowed=True,
                    )
                )
            else:
                operator.is_active = True
                operator.revoked_at = None
                if operator.bootstrap_completed_at is None:
                    operator.bootstrap_allowed = True
            await session.flush()
            await session.execute(
                text("SELECT set_config('app.platform_operator_id', :user_id, true)"),
                {"user_id": str(admin.id)},
            )
            control = await session.scalar(
                select(PlatformUserControl).where(PlatformUserControl.user_id == admin.id)
            )
            if control is not None:
                control.state = "ACTIVE"
                control.reason = None
                control.suspended_until = None
                control.updated_by_user_id = admin.id
                control.updated_at = now

            school_class = await session.scalar(
                select(SchoolClass).where(
                    SchoolClass.organization_id == organization.id,
                    SchoolClass.name == "1.A",
                    SchoolClass.academic_year == "2026/2027",
                )
            )
            if school_class is None:
                school_class = SchoolClass(
                    organization_id=organization.id,
                    name="1.A",
                    academic_year="2026/2027",
                    created_by_user_id=admin.id,
                )
                session.add(school_class)
                await session.flush()
            else:
                school_class.archived_at = None
                school_class.created_by_user_id = admin.id
            for student in students:
                await _ensure_class_student(session, organization.id, school_class.id, student.id)
            await _ensure_teacher_assignment(session, organization.id, school_class.id, teacher.id)

            course = await session.scalar(
                select(Course).where(
                    Course.organization_id == organization.id,
                    Course.title == "Programování v Pythonu",
                )
            )
            if course is None:
                course = Course(
                    organization_id=organization.id,
                    title="Programování v Pythonu",
                    description="Praktický úvod do algoritmického myšlení pro první ročník.",
                    status="PUBLISHED",
                    created_by_user_id=teacher.id,
                )
                session.add(course)
                await session.flush()
            else:
                course.description = "Praktický úvod do algoritmického myšlení pro první ročník."
                course.status = "PUBLISHED"
                course.created_by_user_id = teacher.id

            lesson_specs = (
                (
                    1,
                    "Proměnné a první výpis",
                    "Ulož hodnotu do proměnné a vypiš ji pomocí funkce print().",
                    "jmeno = 'Vepna'\nprint(jmeno)",
                    20,
                ),
                (
                    2,
                    "Podmínky v programu",
                    "Rozhodování pomocí if, elif a else.",
                    "vek = 15\nif vek >= 15:\n    print('Můžeš soutěžit')",
                    30,
                ),
            )
            lessons: list[Lesson] = []
            for position, title, summary, example, minutes in lesson_specs:
                lesson = await session.scalar(
                    select(Lesson).where(
                        Lesson.organization_id == organization.id,
                        Lesson.course_id == course.id,
                        Lesson.position == position,
                    )
                )
                if lesson is None:
                    lesson = Lesson(
                        organization_id=organization.id,
                        course_id=course.id,
                        position=position,
                        title=title,
                        summary=summary,
                        content={
                            "blocks": [
                                {"kind": "text", "text": summary},
                                {"kind": "code", "language": "python", "code": example},
                            ]
                        },
                        estimated_minutes=minutes,
                    )
                    session.add(lesson)
                    await session.flush()
                else:
                    lesson.title = title
                    lesson.summary = summary
                    lesson.content = {
                        "blocks": [
                            {"kind": "text", "text": summary},
                            {"kind": "code", "language": "python", "code": example},
                        ]
                    }
                    lesson.estimated_minutes = minutes
                lessons.append(lesson)

            assignment_specs = (
                (
                    lessons[0],
                    "Pozdrav pro školu",
                    "Vytvoř proměnnou skola a vypiš větu Ahoj, Vepna Demo Gymnázium!",
                    now + timedelta(days=5),
                ),
                (
                    lessons[1],
                    "Rozhodnutí podle bodů",
                    "Pomocí podmínky vypiš splněno pro hodnotu alespoň 60 bodů.",
                    now + timedelta(days=12),
                ),
            )
            assignments: list[Assignment] = []
            for lesson, title, instructions, due_at in assignment_specs:
                assignment = await session.scalar(
                    select(Assignment).where(
                        Assignment.organization_id == organization.id,
                        Assignment.class_id == school_class.id,
                        Assignment.lesson_id == lesson.id,
                        Assignment.title == title,
                    )
                )
                if assignment is None:
                    assignment = Assignment(
                        organization_id=organization.id,
                        class_id=school_class.id,
                        lesson_id=lesson.id,
                        title=title,
                        instructions=instructions,
                        due_at=due_at,
                        status="PUBLISHED",
                        published_at=now,
                        created_by_user_id=teacher.id,
                    )
                    session.add(assignment)
                    await session.flush()
                else:
                    assignment.instructions = instructions
                    assignment.due_at = due_at
                    assignment.status = "PUBLISHED"
                    assignment.published_at = assignment.published_at or now
                    assignment.created_by_user_id = teacher.id
                assignments.append(assignment)

            reviewed = await session.scalar(
                select(Submission).where(
                    Submission.organization_id == organization.id,
                    Submission.assignment_id == assignments[0].id,
                    Submission.student_user_id == students[1].id,
                    Submission.attempt_no == 1,
                )
            )
            if reviewed is None:
                session.add(
                    Submission(
                        organization_id=organization.id,
                        assignment_id=assignments[0].id,
                        student_user_id=students[1].id,
                        attempt_no=1,
                        code="skola = 'Vepna Demo Gymnázium'\nprint(f'Ahoj, {skola}!')",
                        status="GRADED",
                        score_percent=96,
                        feedback={
                            "message": "Výborně. Řešení je čitelné a používá vhodný f-string."
                        },
                        submitted_at=now - timedelta(days=2),
                        reviewed_by_user_id=teacher.id,
                        reviewed_at=now - timedelta(days=1),
                    )
                )
            else:
                reviewed.code = "skola = 'Vepna Demo Gymnázium'\nprint(f'Ahoj, {skola}!')"
                reviewed.status = "GRADED"
                reviewed.score_percent = 96
                reviewed.feedback = {
                    "message": "Výborně. Řešení je čitelné a používá vhodný f-string."
                }
                reviewed.reviewed_by_user_id = teacher.id

        print(
            "Seeded vepna-demo: independently authorized platform operator/admin, "
            "teacher, three fictional students, "
            "one class, two lessons, two published assignments and one reviewed submission."
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
