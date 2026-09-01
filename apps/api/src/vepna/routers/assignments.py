"""Assignments and student submission endpoints."""

from datetime import UTC, datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import false, func, select
from sqlalchemy.orm import aliased

from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.domain_access import load_assignment, load_class, load_lesson
from vepna.errors import ConflictError, NotFoundError
from vepna.models import Assignment, AuditLog, Lesson, Submission, User
from vepna.notification_service import (
    notify_assignment_published,
    notify_submission_created,
    notify_submission_graded,
)
from vepna.pagination import PaginationParams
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


class ReviewSubmissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["GRADED", "RETURNED"]
    score_percent: int | None = Field(default=None, ge=0, le=100)
    feedback: str = Field(min_length=1, max_length=4000)

    @field_validator("feedback")
    @classmethod
    def normalize_feedback(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("feedback must not be blank")
        return value

    @model_validator(mode="after")
    def graded_submission_has_score(self) -> "ReviewSubmissionRequest":
        if self.status == "GRADED" and self.score_percent is None:
            raise ValueError("score_percent is required for a graded submission")
        return self


class AssignmentResponse(BaseModel):
    id: UUID
    class_id: UUID
    lesson_id: UUID
    course_id: UUID
    lesson_title: str
    title: str
    instructions: str
    due_at: datetime | None
    status: str
    published_at: datetime | None
    student_state: Literal["NOT_SUBMITTED", "SUBMITTED", "GRADED", "RETURNED"] | None = None
    latest_submission: "LatestSubmissionResponse | None" = None


class LatestSubmissionResponse(BaseModel):
    id: UUID
    attempt_no: int
    status: Literal["SUBMITTED", "GRADED", "RETURNED"]
    score_percent: int | None
    feedback: dict[str, object] | None
    submitted_at: datetime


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
    reviewed_by_user_id: UUID | None
    reviewed_at: datetime | None


def _assignment_response(
    assignment: Assignment,
    lesson: Lesson,
    latest_submission: Submission | None = None,
    *,
    student_view: bool = False,
) -> AssignmentResponse:
    return AssignmentResponse(
        id=assignment.id,
        class_id=assignment.class_id,
        lesson_id=assignment.lesson_id,
        course_id=lesson.course_id,
        lesson_title=lesson.title,
        title=assignment.title,
        instructions=assignment.instructions,
        due_at=assignment.due_at,
        status=assignment.status,
        published_at=assignment.published_at,
        student_state=cast(
            Literal["NOT_SUBMITTED", "SUBMITTED", "GRADED", "RETURNED"] | None,
            latest_submission.status
            if latest_submission is not None
            else "NOT_SUBMITTED"
            if student_view
            else None,
        ),
        latest_submission=(
            LatestSubmissionResponse(
                id=latest_submission.id,
                attempt_no=latest_submission.attempt_no,
                status=cast(Literal["SUBMITTED", "GRADED", "RETURNED"], latest_submission.status),
                score_percent=latest_submission.score_percent,
                feedback=latest_submission.feedback,
                submitted_at=latest_submission.submitted_at,
            )
            if latest_submission is not None
            else None
        ),
    )


def _submission_response(submission: Submission, student_name: str) -> SubmissionResponse:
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
        reviewed_by_user_id=submission.reviewed_by_user_id,
        reviewed_at=submission.reviewed_at,
    )


@router.get("/classes/{class_id}/assignments", response_model=list[AssignmentResponse])
async def list_assignments(
    class_id: UUID,
    principal: CurrentPrincipal,
    pagination: PaginationParams,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    course_id: UUID | None = None,
    state: Literal["NOT_SUBMITTED", "SUBMITTED", "GRADED", "RETURNED", "DRAFT", "PUBLISHED"]
    | None = None,
    sort: Literal["DUE", "NEWEST", "OLDEST", "TITLE", "STATUS"] = "DUE",
) -> list[AssignmentResponse]:
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        latest_attempt = (
            select(func.max(Submission.attempt_no))
            .where(
                Submission.organization_id == principal.organization_id,
                Submission.assignment_id == Assignment.id,
                Submission.student_user_id == principal.user_id,
            )
            .correlate(Assignment)
            .scalar_subquery()
        )
        latest_submission = aliased(Submission)
        statement = (
            select(Assignment, Lesson, latest_submission)
            .join(Lesson, Lesson.id == Assignment.lesson_id)
            .outerjoin(
                latest_submission,
                (latest_submission.organization_id == Assignment.organization_id)
                & (latest_submission.assignment_id == Assignment.id)
                & (latest_submission.student_user_id == principal.user_id)
                & (latest_submission.attempt_no == latest_attempt),
            )
            .where(
                Assignment.organization_id == principal.organization_id,
                Assignment.class_id == class_id,
                Assignment.status != "ARCHIVED",
            )
        )
        if principal.role == "STUDENT":
            statement = statement.where(Assignment.status == "PUBLISHED")
            if state == "NOT_SUBMITTED":
                statement = statement.where(latest_submission.id.is_(None))
            elif state in {"SUBMITTED", "GRADED", "RETURNED"}:
                statement = statement.where(latest_submission.status == state)
            elif state in {"DRAFT", "PUBLISHED"}:
                statement = statement.where(false())
        elif state in {"DRAFT", "PUBLISHED"}:
            statement = statement.where(Assignment.status == state)
        elif state is not None:
            statement = statement.where(false())
        if q is not None:
            pattern = f"%{q.strip()}%"
            statement = statement.where(
                Assignment.title.ilike(pattern) | Lesson.title.ilike(pattern)
            )
        if course_id is not None:
            statement = statement.where(Lesson.course_id == course_id)
        ordering = {
            "DUE": (
                Assignment.due_at.is_(None),
                Assignment.due_at,
                Assignment.created_at.desc(),
                Assignment.id,
            ),
            "NEWEST": (Assignment.created_at.desc(), Assignment.id.desc()),
            "OLDEST": (Assignment.created_at, Assignment.id),
            "TITLE": (Assignment.title, Assignment.id),
            "STATUS": (Assignment.status, Assignment.title, Assignment.id),
        }[sort]
        rows = (
            await session.execute(
                statement.order_by(*ordering).limit(pagination.limit).offset(pagination.offset)
            )
        ).all()
    return [
        _assignment_response(
            assignment,
            lesson,
            latest_submission if principal.role == "STUDENT" else None,
            student_view=principal.role == "STUDENT",
        )
        for assignment, lesson, latest_submission in rows
    ]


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
        school_class = await load_class(session, principal, class_id, require_edit=True)
        lesson = await load_lesson(session, principal, payload.lesson_id, require_edit=True)
        if school_class is None or lesson is None:
            raise NotFoundError()
        assignment = Assignment(
            organization_id=principal.organization_id,
            class_id=class_id,
            lesson_id=payload.lesson_id,
            title=payload.title.strip(),
            instructions=payload.instructions.strip(),
            due_at=payload.due_at,
            status="DRAFT",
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


@router.patch("/assignments/{assignment_id}/publish", response_model=AssignmentResponse)
async def publish_assignment(
    assignment_id: UUID, principal: CurrentPrincipal
) -> AssignmentResponse:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        assignment = await load_assignment(
            session,
            principal,
            assignment_id,
            for_update=True,
            require_edit=True,
        )
        if assignment is None:
            raise NotFoundError()
        if assignment.status == "ARCHIVED":
            raise ConflictError("Archivovanou úlohu nelze publikovat.")
        lesson = await load_lesson(session, principal, assignment.lesson_id)
        if lesson is None:
            raise NotFoundError()
        if assignment.status != "PUBLISHED":
            assignment.status = "PUBLISHED"
            assignment.published_at = datetime.now(UTC)
            await notify_assignment_published(session, assignment)
            session.add(
                AuditLog(
                    organization_id=principal.organization_id,
                    actor_user_id=principal.user_id,
                    action="assignment.publish",
                    resource_type="assignment",
                    resource_id=str(assignment.id),
                    event_metadata={"class_id": str(assignment.class_id)},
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
    assignment_id: UUID, principal: CurrentPrincipal, pagination: PaginationParams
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
        statement = statement.limit(pagination.limit).offset(pagination.offset)
        rows = (await session.execute(statement)).all()
    return [_submission_response(submission, user.display_name) for submission, user in rows]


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
        await notify_submission_created(session, assignment, submission, student_name)
    return _submission_response(submission, student_name)


@router.patch(
    "/submissions/{submission_id}/review",
    response_model=SubmissionResponse,
)
async def review_submission(
    submission_id: UUID,
    payload: ReviewSubmissionRequest,
    principal: CurrentPrincipal,
) -> SubmissionResponse:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        row = (
            await session.execute(
                select(Submission, User.display_name)
                .join(User, User.id == Submission.student_user_id)
                .where(
                    Submission.organization_id == principal.organization_id,
                    Submission.id == submission_id,
                )
                .with_for_update(of=Submission)
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError()
        submission, student_name = row
        assignment = await load_assignment(
            session,
            principal,
            submission.assignment_id,
            require_edit=True,
        )
        if assignment is None:
            raise NotFoundError()
        submission.status = payload.status
        submission.score_percent = payload.score_percent
        submission.feedback = {"message": payload.feedback}
        submission.reviewed_by_user_id = principal.user_id
        submission.reviewed_at = datetime.now(UTC)
        if payload.status == "GRADED":
            await notify_submission_graded(session, assignment, submission)
        session.add(
            AuditLog(
                organization_id=principal.organization_id,
                actor_user_id=principal.user_id,
                action="submission.review",
                resource_type="submission",
                resource_id=str(submission.id),
                event_metadata={
                    "assignment_id": str(assignment.id),
                    "status": payload.status,
                    "score_percent": payload.score_percent,
                },
            )
        )
    return _submission_response(submission, student_name)
