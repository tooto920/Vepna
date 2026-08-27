"""Assignments and student submission endpoints."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.domain_access import load_assignment, load_class, load_lesson
from vepna.errors import ConflictError, NotFoundError
from vepna.models import Assignment, AuditLog, Lesson, Submission, User
from vepna.policy import require_role

router = APIRouter(tags=["assignments"])


class CreateAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lesson_id: UUID
    title: str = Field(min_length=1, max_length=200)
    instructions: str = Field(default="", max_length=4000)
    due_at: datetime | None = None

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("title must not be blank")
        return value

    @field_validator("instructions")
    @classmethod
    def normalize_instructions(cls, value: str) -> str:
        return value.strip()

    @field_validator("due_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("due_at must include a timezone")
        return value


class SubmissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=65536)


class AssignmentResponse(BaseModel):
    id: UUID
    class_id: UUID
    lesson_id: UUID
    lesson_title: str
    title: str
    instructions: str
    due_at: datetime | None


class SubmissionResponse(BaseModel):
    id: UUID
    assignment_id: UUID
    student_user_id: UUID
    student_name: str
    attempt_no: int
    code: str
    status: str
    score_percent: int | None
    feedback: dict[str, object] | None
    submitted_at: datetime


def _assignment_response(assignment: Assignment, lesson: Lesson) -> AssignmentResponse:
    return AssignmentResponse(
        id=assignment.id,
        class_id=assignment.class_id,
        lesson_id=assignment.lesson_id,
        lesson_title=lesson.title,
        title=assignment.title,
        instructions=assignment.instructions,
        due_at=assignment.due_at,
    )


@router.get("/classes/{class_id}/assignments", response_model=list[AssignmentResponse])
async def list_assignments(class_id: UUID, principal: CurrentPrincipal) -> list[AssignmentResponse]:
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        rows = (
            await session.execute(
                select(Assignment, Lesson)
                .join(Lesson, Lesson.id == Assignment.lesson_id)
                .where(
                    Assignment.organization_id == principal.organization_id,
                    Assignment.class_id == class_id,
                )
                .order_by(Assignment.due_at.is_(None), Assignment.due_at, Assignment.created_at)
            )
        ).all()
    return [_assignment_response(assignment, lesson) for assignment, lesson in rows]


@router.post(
    "/classes/{class_id}/assignments",
    response_model=AssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_assignment(
    class_id: UUID, payload: CreateAssignmentRequest, principal: CurrentPrincipal
) -> AssignmentResponse:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        lesson = await load_lesson(session, principal, payload.lesson_id)
        if school_class is None or lesson is None:
            raise NotFoundError()
        assignment = Assignment(
            organization_id=principal.organization_id,
            class_id=class_id,
            lesson_id=payload.lesson_id,
            title=payload.title.strip(),
            instructions=payload.instructions.strip(),
            due_at=payload.due_at,
            created_by_user_id=principal.user_id,
        )
        session.add(assignment)
        await session.flush()
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="assignment.create",
                resource_type="assignment",
                resource_id=str(assignment.id),
                event_metadata={"class_id": str(class_id), "lesson_id": str(payload.lesson_id)},
            )
        )
    return _assignment_response(assignment, lesson)


@router.get("/assignments/{assignment_id}", response_model=AssignmentResponse)
async def get_assignment(assignment_id: UUID, principal: CurrentPrincipal) -> AssignmentResponse:
    async with db_session(principal.organization_id) as session:
        assignment = await load_assignment(session, principal, assignment_id)
        if assignment is None:
            raise NotFoundError()
        lesson = await load_lesson(session, principal, assignment.lesson_id)
    if lesson is None:
        raise NotFoundError()
    return _assignment_response(assignment, lesson)


@router.get("/assignments/{assignment_id}/submissions", response_model=list[SubmissionResponse])
async def list_submissions(
    assignment_id: UUID, principal: CurrentPrincipal
) -> list[SubmissionResponse]:
    async with db_session(principal.organization_id) as session:
        assignment = await load_assignment(session, principal, assignment_id)
        if assignment is None:
            raise NotFoundError()
        statement = (
            select(Submission, User)
            .join(User, User.id == Submission.student_user_id)
            .where(
                Submission.organization_id == principal.organization_id,
                Submission.assignment_id == assignment_id,
            )
            .order_by(Submission.student_user_id, Submission.attempt_no)
        )
        if principal.role == "STUDENT":
            statement = statement.where(Submission.student_user_id == principal.user_id)
        rows = (await session.execute(statement)).all()
    return [
        SubmissionResponse(
            id=submission.id,
            assignment_id=submission.assignment_id,
            student_user_id=submission.student_user_id,
            student_name=user.display_name,
            attempt_no=submission.attempt_no,
            code=submission.code,
            status=submission.status,
            score_percent=submission.score_percent,
            feedback=submission.feedback,
            submitted_at=submission.submitted_at,
        )
        for submission, user in rows
    ]


@router.post(
    "/assignments/{assignment_id}/submissions",
    response_model=SubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_submission(
    assignment_id: UUID, payload: SubmissionRequest, principal: CurrentPrincipal
) -> SubmissionResponse:
    require_role(principal, {"STUDENT"})
    async with db_session(principal.organization_id) as session:
        assignment = await load_assignment(session, principal, assignment_id, for_update=True)
        if assignment is None:
            raise NotFoundError()
        max_attempt = await session.scalar(
            select(func.coalesce(func.max(Submission.attempt_no), 0)).where(
                Submission.organization_id == principal.organization_id,
                Submission.assignment_id == assignment_id,
                Submission.student_user_id == principal.user_id,
            )
        )
        next_attempt = int(max_attempt or 0) + 1
        submission = Submission(
            organization_id=principal.organization_id,
            assignment_id=assignment_id,
            student_user_id=principal.user_id,
            attempt_no=next_attempt,
            code=payload.code,
            status="SUBMITTED",
            submitted_at=datetime.now(UTC),
        )
        session.add(submission)
        await session.flush()
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="submission.create",
                resource_type="submission",
                resource_id=str(submission.id),
                event_metadata={"assignment_id": str(assignment_id), "attempt": next_attempt},
            )
        )
        student_name = await session.scalar(
            select(User.display_name).where(User.id == principal.user_id)
        )
    if student_name is None:
        raise ConflictError("Účet studenta není aktivní.")
    return SubmissionResponse(
        id=submission.id,
        assignment_id=submission.assignment_id,
        student_user_id=submission.student_user_id,
        student_name=student_name,
        attempt_no=submission.attempt_no,
        code=submission.code,
        status=submission.status,
        score_percent=submission.score_percent,
        feedback=submission.feedback,
        submitted_at=submission.submitted_at,
    )
