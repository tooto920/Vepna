"""Real student progress and teacher class insights from persisted learning data."""

from collections import defaultdict
from datetime import datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import Subquery

from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.domain_access import load_class
from vepna.errors import NotFoundError
from vepna.models import (
    Assignment,
    ClassMembership,
    Course,
    Lesson,
    Membership,
    SchoolClass,
    Submission,
    User,
)
from vepna.pagination import PaginationParams
from vepna.policy import require_role
from vepna.progress_service import ProgressSummary, summarize_progress

router = APIRouter(tags=["progress"])
MAX_INSIGHT_ITEMS = 200


class ProgressTotals(BaseModel):
    total_assignments: int
    submitted_assignments: int
    graded_assignments: int
    awaiting_grading: int
    returned_assignments: int
    missing_assignments: int
    completion_percent: int
    average_score_percent: int | None


class CourseProgress(ProgressTotals):
    course_id: UUID
    course_title: str


class AssignmentProgress(BaseModel):
    assignment_id: UUID
    class_id: UUID
    course_id: UUID
    course_title: str
    lesson_title: str
    title: str
    due_at: datetime | None
    state: Literal["NOT_SUBMITTED", "SUBMITTED", "GRADED", "RETURNED"]
    score_percent: int | None
    feedback: str | None
    submitted_at: datetime | None


class StudentProgressResponse(BaseModel):
    summary: ProgressTotals
    courses: list[CourseProgress]
    courses_truncated: bool
    next_assignment: AssignmentProgress | None
    recent_results: list[AssignmentProgress]


class StudentInsight(ProgressTotals):
    student_user_id: UUID
    student_name: str


class AssignmentInsight(BaseModel):
    assignment_id: UUID
    title: str
    course_id: UUID
    course_title: str
    due_at: datetime | None
    student_count: int
    submitted_count: int
    graded_count: int
    grading_backlog: int
    missing_count: int
    completion_percent: int


class ClassInsightsResponse(ProgressTotals):
    class_id: UUID
    class_name: str
    student_count: int
    published_assignment_count: int
    expected_submissions: int
    courses: list[CourseProgress]
    assignments: list[AssignmentInsight]
    students: list[StudentInsight]
    courses_truncated: bool
    assignments_truncated: bool
    students_truncated: bool


class ClassSubmissionResponse(BaseModel):
    submission_id: UUID
    assignment_id: UUID
    assignment_title: str
    course_id: UUID
    course_title: str
    student_user_id: UUID
    student_name: str
    attempt_no: int
    status: Literal["SUBMITTED", "GRADED", "RETURNED"]
    score_percent: int | None
    submitted_at: datetime
    reviewed_at: datetime | None


def _totals(summary: ProgressSummary) -> ProgressTotals:
    return ProgressTotals(
        total_assignments=summary.total,
        submitted_assignments=summary.submitted,
        graded_assignments=summary.graded,
        awaiting_grading=summary.awaiting_grading,
        returned_assignments=summary.returned,
        missing_assignments=summary.missing,
        completion_percent=summary.completion_percent,
        average_score_percent=summary.average_score_percent,
    )


def _feedback_message(feedback: dict[str, object] | None) -> str | None:
    message = feedback.get("message") if feedback else None
    return message if isinstance(message, str) else None


def _progress_item(
    assignment: Assignment,
    lesson: Lesson,
    course: Course,
    submission: Submission | None,
) -> AssignmentProgress:
    return AssignmentProgress(
        assignment_id=assignment.id,
        class_id=assignment.class_id,
        course_id=course.id,
        course_title=course.title,
        lesson_title=lesson.title,
        title=assignment.title,
        due_at=assignment.due_at,
        state=cast(
            Literal["NOT_SUBMITTED", "SUBMITTED", "GRADED", "RETURNED"],
            submission.status if submission is not None else "NOT_SUBMITTED",
        ),
        score_percent=submission.score_percent if submission is not None else None,
        feedback=_feedback_message(submission.feedback) if submission is not None else None,
        submitted_at=submission.submitted_at if submission is not None else None,
    )


def _latest_submission_alias(
    organization_id: UUID, student_user_id: UUID | None = None
) -> tuple[Subquery, type[Submission], ColumnElement[bool]]:
    filters = [Submission.organization_id == organization_id]
    if student_user_id is not None:
        filters.append(Submission.student_user_id == student_user_id)
    latest_attempts = (
        select(
            Submission.organization_id.label("organization_id"),
            Submission.assignment_id.label("assignment_id"),
            Submission.student_user_id.label("student_user_id"),
            func.max(Submission.attempt_no).label("attempt_no"),
        )
        .where(*filters)
        .group_by(
            Submission.organization_id,
            Submission.assignment_id,
            Submission.student_user_id,
        )
        .subquery()
    )
    latest = aliased(Submission)
    join_condition = and_(
        latest.organization_id == latest_attempts.c.organization_id,
        latest.assignment_id == latest_attempts.c.assignment_id,
        latest.student_user_id == latest_attempts.c.student_user_id,
        latest.attempt_no == latest_attempts.c.attempt_no,
    )
    return latest_attempts, latest, join_condition


@router.get("/progress/me", response_model=StudentProgressResponse)
async def get_my_progress(principal: CurrentPrincipal) -> StudentProgressResponse:
    require_role(principal, {"STUDENT"})
    latest_attempts, latest, latest_join = _latest_submission_alias(
        principal.organization_id, principal.user_id
    )
    async with db_session(principal.organization_id) as session:
        rows = (
            await session.execute(
                select(Assignment, Lesson, Course, latest)
                .join(
                    ClassMembership,
                    and_(
                        ClassMembership.organization_id == Assignment.organization_id,
                        ClassMembership.class_id == Assignment.class_id,
                    ),
                )
                .join(
                    SchoolClass,
                    and_(
                        SchoolClass.organization_id == Assignment.organization_id,
                        SchoolClass.id == Assignment.class_id,
                    ),
                )
                .join(
                    Lesson,
                    and_(
                        Lesson.organization_id == Assignment.organization_id,
                        Lesson.id == Assignment.lesson_id,
                    ),
                )
                .join(
                    Course,
                    and_(
                        Course.organization_id == Lesson.organization_id,
                        Course.id == Lesson.course_id,
                    ),
                )
                .outerjoin(
                    latest_attempts,
                    and_(
                        latest_attempts.c.organization_id == Assignment.organization_id,
                        latest_attempts.c.assignment_id == Assignment.id,
                        latest_attempts.c.student_user_id == principal.user_id,
                    ),
                )
                .outerjoin(latest, latest_join)
                .where(
                    Assignment.organization_id == principal.organization_id,
                    Assignment.status == "PUBLISHED",
                    ClassMembership.student_user_id == principal.user_id,
                    SchoolClass.archived_at.is_(None),
                    Course.status == "PUBLISHED",
                )
                .order_by(
                    Course.title, Assignment.due_at.is_(None), Assignment.due_at, Assignment.id
                )
            )
        ).all()

    submissions = [submission for _, _, _, submission in rows]
    summary = summarize_progress(
        (submission.status if submission is not None else None for submission in submissions),
        (
            submission.score_percent
            if submission is not None and submission.status == "GRADED"
            else None
            for submission in submissions
        ),
    )
    by_course: dict[UUID, list[tuple[Assignment, Lesson, Course, Submission | None]]] = defaultdict(
        list
    )
    for row in rows:
        by_course[row[2].id].append((row[0], row[1], row[2], row[3]))
    course_progress: list[CourseProgress] = []
    for course_rows in by_course.values():
        course = course_rows[0][2]
        course_summary = summarize_progress(
            (item[3].status if item[3] is not None else None for item in course_rows),
            (
                item[3].score_percent
                if item[3] is not None and item[3].status == "GRADED"
                else None
                for item in course_rows
            ),
        )
        course_progress.append(
            CourseProgress(
                course_id=course.id,
                course_title=course.title,
                **_totals(course_summary).model_dump(),
            )
        )

    actionable = [row for row in rows if row[3] is None or row[3].status == "RETURNED"]
    actionable.sort(
        key=lambda row: (
            row[0].due_at is None,
            row[0].due_at.timestamp() if row[0].due_at is not None else float("inf"),
            (row[0].published_at or row[0].created_at).timestamp(),
            str(row[0].id),
        )
    )
    graded = [row for row in rows if row[3] is not None and row[3].status == "GRADED"]
    graded.sort(key=lambda row: row[3].reviewed_at or row[3].submitted_at, reverse=True)
    return StudentProgressResponse(
        summary=_totals(summary),
        courses=sorted(course_progress, key=lambda item: item.course_title.casefold())[
            :MAX_INSIGHT_ITEMS
        ],
        courses_truncated=len(course_progress) > MAX_INSIGHT_ITEMS,
        next_assignment=_progress_item(*actionable[0]) if actionable else None,
        recent_results=[_progress_item(*row) for row in graded[:5]],
    )


@router.get("/classes/{class_id}/insights", response_model=ClassInsightsResponse)
async def get_class_insights(class_id: UUID, principal: CurrentPrincipal) -> ClassInsightsResponse:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    latest_attempts, latest, latest_join = _latest_submission_alias(principal.organization_id)
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        student_rows = (
            await session.execute(
                select(User.id, User.display_name)
                .join(
                    Membership,
                    and_(
                        Membership.user_id == User.id,
                        Membership.organization_id == principal.organization_id,
                    ),
                )
                .join(
                    ClassMembership,
                    and_(
                        ClassMembership.organization_id == Membership.organization_id,
                        ClassMembership.student_user_id == Membership.user_id,
                    ),
                )
                .where(
                    ClassMembership.class_id == class_id,
                    Membership.role == "STUDENT",
                    Membership.is_active.is_(True),
                    User.is_active.is_(True),
                )
                .order_by(User.display_name, User.id)
            )
        ).all()
        assignment_rows = (
            await session.execute(
                select(Assignment, Lesson, Course)
                .join(
                    Lesson,
                    and_(
                        Lesson.organization_id == Assignment.organization_id,
                        Lesson.id == Assignment.lesson_id,
                    ),
                )
                .join(
                    Course,
                    and_(
                        Course.organization_id == Lesson.organization_id,
                        Course.id == Lesson.course_id,
                    ),
                )
                .where(
                    Assignment.organization_id == principal.organization_id,
                    Assignment.class_id == class_id,
                    Assignment.status == "PUBLISHED",
                    Course.status == "PUBLISHED",
                )
                .order_by(Course.title, Assignment.title, Assignment.id)
            )
        ).all()
        submission_rows = (
            (
                await session.execute(
                    select(latest)
                    .join(latest_attempts, latest_join)
                    .join(
                        Assignment,
                        and_(
                            Assignment.organization_id == latest.organization_id,
                            Assignment.id == latest.assignment_id,
                        ),
                    )
                    .where(
                        latest.organization_id == principal.organization_id,
                        Assignment.class_id == class_id,
                        Assignment.status == "PUBLISHED",
                    )
                )
            )
            .scalars()
            .all()
        )

    assignment_by_id = {
        assignment.id: (assignment, lesson, course)
        for assignment, lesson, course in assignment_rows
    }
    active_student_ids = {student_id for student_id, _ in student_rows}
    latest_by_pair = {
        (submission.assignment_id, submission.student_user_id): submission
        for submission in submission_rows
        if submission.assignment_id in assignment_by_id
        and submission.student_user_id in active_student_ids
    }
    all_states: list[str | None] = []
    all_scores: list[int | None] = []
    for assignment_id in assignment_by_id:
        for student_id in active_student_ids:
            submission = latest_by_pair.get((assignment_id, student_id))
            all_states.append(submission.status if submission else None)
            all_scores.append(
                submission.score_percent if submission and submission.status == "GRADED" else None
            )
    class_summary = summarize_progress(all_states, all_scores)

    student_insights: list[StudentInsight] = []
    for student_id, student_name in student_rows:
        submissions = [
            latest_by_pair.get((assignment_id, student_id)) for assignment_id in assignment_by_id
        ]
        student_summary = summarize_progress(
            (submission.status if submission else None for submission in submissions),
            (
                submission.score_percent if submission and submission.status == "GRADED" else None
                for submission in submissions
            ),
        )
        student_insights.append(
            StudentInsight(
                student_user_id=student_id,
                student_name=student_name,
                **_totals(student_summary).model_dump(),
            )
        )

    assignment_insights: list[AssignmentInsight] = []
    for assignment, _lesson, course in assignment_rows:
        submissions = [
            latest_by_pair.get((assignment.id, student_id)) for student_id in active_student_ids
        ]
        item_summary = summarize_progress(
            (submission.status if submission else None for submission in submissions),
            (
                submission.score_percent if submission and submission.status == "GRADED" else None
                for submission in submissions
            ),
        )
        assignment_insights.append(
            AssignmentInsight(
                assignment_id=assignment.id,
                title=assignment.title,
                course_id=course.id,
                course_title=course.title,
                due_at=assignment.due_at,
                student_count=len(active_student_ids),
                submitted_count=item_summary.submitted,
                graded_count=item_summary.graded,
                grading_backlog=item_summary.awaiting_grading,
                missing_count=item_summary.missing,
                completion_percent=item_summary.completion_percent,
            )
        )

    course_insights: list[CourseProgress] = []
    by_course: dict[UUID, list[Assignment]] = defaultdict(list)
    courses_by_id: dict[UUID, Course] = {}
    for assignment, _lesson, course in assignment_rows:
        by_course[course.id].append(assignment)
        courses_by_id[course.id] = course
    for course_id, course_assignments in by_course.items():
        submissions = [
            latest_by_pair.get((assignment.id, student_id))
            for assignment in course_assignments
            for student_id in active_student_ids
        ]
        course_summary = summarize_progress(
            (submission.status if submission else None for submission in submissions),
            (
                submission.score_percent if submission and submission.status == "GRADED" else None
                for submission in submissions
            ),
        )
        course_insights.append(
            CourseProgress(
                course_id=course_id,
                course_title=courses_by_id[course_id].title,
                **_totals(course_summary).model_dump(),
            )
        )

    return ClassInsightsResponse(
        class_id=school_class.id,
        class_name=school_class.name,
        student_count=len(active_student_ids),
        published_assignment_count=len(assignment_by_id),
        expected_submissions=class_summary.total,
        courses=sorted(course_insights, key=lambda item: item.course_title.casefold())[
            :MAX_INSIGHT_ITEMS
        ],
        assignments=assignment_insights[:MAX_INSIGHT_ITEMS],
        students=student_insights[:MAX_INSIGHT_ITEMS],
        courses_truncated=len(course_insights) > MAX_INSIGHT_ITEMS,
        assignments_truncated=len(assignment_insights) > MAX_INSIGHT_ITEMS,
        students_truncated=len(student_insights) > MAX_INSIGHT_ITEMS,
        **_totals(class_summary).model_dump(),
    )


@router.get("/classes/{class_id}/submissions", response_model=list[ClassSubmissionResponse])
async def search_class_submissions(
    class_id: UUID,
    principal: CurrentPrincipal,
    pagination: PaginationParams,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    course_id: UUID | None = None,
    assignment_id: UUID | None = None,
    status: Literal["SUBMITTED", "GRADED", "RETURNED"] | None = None,
    sort: Literal["NEWEST", "OLDEST", "STUDENT", "SCORE"] = "NEWEST",
) -> list[ClassSubmissionResponse]:
    require_role(principal, {"TEACHER", "SCHOOL_ADMIN"})
    latest_attempts, latest, latest_join = _latest_submission_alias(principal.organization_id)
    async with db_session(principal.organization_id) as session:
        school_class = await load_class(session, principal, class_id)
        if school_class is None:
            raise NotFoundError()
        statement = (
            select(latest, Assignment, Course, User.display_name)
            .join(latest_attempts, latest_join)
            .join(
                Assignment,
                and_(
                    Assignment.organization_id == latest.organization_id,
                    Assignment.id == latest.assignment_id,
                ),
            )
            .join(
                Lesson,
                and_(
                    Lesson.organization_id == Assignment.organization_id,
                    Lesson.id == Assignment.lesson_id,
                ),
            )
            .join(
                Course,
                and_(
                    Course.organization_id == Lesson.organization_id, Course.id == Lesson.course_id
                ),
            )
            .join(User, User.id == latest.student_user_id)
            .join(
                ClassMembership,
                and_(
                    ClassMembership.organization_id == latest.organization_id,
                    ClassMembership.class_id == Assignment.class_id,
                    ClassMembership.student_user_id == latest.student_user_id,
                ),
            )
            .where(
                latest.organization_id == principal.organization_id,
                Assignment.class_id == class_id,
                Assignment.status == "PUBLISHED",
                User.is_active.is_(True),
            )
        )
        if q is not None:
            pattern = f"%{q.strip()}%"
            statement = statement.where(
                or_(User.display_name.ilike(pattern), Assignment.title.ilike(pattern))
            )
        if course_id is not None:
            statement = statement.where(Course.id == course_id)
        if assignment_id is not None:
            statement = statement.where(Assignment.id == assignment_id)
        if status is not None:
            statement = statement.where(latest.status == status)
        order = {
            "NEWEST": (latest.submitted_at.desc(), latest.id.desc()),
            "OLDEST": (latest.submitted_at, latest.id),
            "STUDENT": (User.display_name, latest.submitted_at.desc(), latest.id),
            "SCORE": (latest.score_percent.is_(None), latest.score_percent.desc(), latest.id),
        }[sort]
        rows = (
            await session.execute(
                statement.order_by(*order).limit(pagination.limit).offset(pagination.offset)
            )
        ).all()
    return [
        ClassSubmissionResponse(
            submission_id=submission.id,
            assignment_id=assignment.id,
            assignment_title=assignment.title,
            course_id=course.id,
            course_title=course.title,
            student_user_id=submission.student_user_id,
            student_name=student_name,
            attempt_no=submission.attempt_no,
            status=submission.status,
            score_percent=submission.score_percent,
            submitted_at=submission.submitted_at,
            reviewed_at=submission.reviewed_at,
        )
        for submission, assignment, course, student_name in rows
    ]
