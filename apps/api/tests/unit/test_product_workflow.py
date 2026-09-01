from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from vepna.auth import SessionPrincipal
from vepna.errors import NotFoundError
from vepna.models import Assignment, AuditLog, Lesson, Submission, User
from vepna.routers import assignments as assignment_routes


class _RowResult:
    def __init__(self, row: tuple[Submission, User] | None) -> None:
        self._row = row

    def one_or_none(self) -> tuple[Submission, User] | None:
        return self._row


class _Session:
    def __init__(self, row: tuple[Submission, User] | None = None) -> None:
        self.row = row
        self.added: list[object] = []

    async def execute(self, _statement: object) -> _RowResult:
        return _RowResult(self.row)

    def add(self, value: object) -> None:
        self.added.append(value)


def _principal(role: str = "TEACHER") -> SessionPrincipal:
    return SessionPrincipal(
        session_id=uuid4(),
        user_id=uuid4(),
        organization_id=uuid4(),
        role=role,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _assignment(principal: SessionPrincipal) -> tuple[Assignment, Lesson]:
    course_id = uuid4()
    lesson = Lesson(
        id=uuid4(),
        organization_id=principal.organization_id,
        course_id=course_id,
        position=1,
        title="Lekce",
        summary="",
        content={},
        estimated_minutes=20,
    )
    assignment = Assignment(
        id=uuid4(),
        organization_id=principal.organization_id,
        class_id=uuid4(),
        lesson_id=lesson.id,
        title="Úloha",
        instructions="Zadání",
        status="DRAFT",
        created_by_user_id=principal.user_id,
    )
    return assignment, lesson


@pytest.mark.asyncio
async def test_teacher_can_publish_an_authorized_draft(monkeypatch: pytest.MonkeyPatch) -> None:
    principal = _principal()
    assignment, lesson = _assignment(principal)
    fake_session = _Session()

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    async def fake_load_assignment(*_args, **kwargs):
        assert kwargs == {"for_update": True, "require_edit": True}
        return assignment

    async def fake_load_lesson(*_args, **_kwargs):
        return lesson

    async def fake_notify(*_args, **_kwargs):
        return None

    monkeypatch.setattr(assignment_routes, "db_session", fake_db_session)
    monkeypatch.setattr(assignment_routes, "load_assignment", fake_load_assignment)
    monkeypatch.setattr(assignment_routes, "load_lesson", fake_load_lesson)
    monkeypatch.setattr(assignment_routes, "notify_assignment_published", fake_notify)

    response = await assignment_routes.publish_assignment(assignment.id, principal)

    assert response.status == "PUBLISHED"
    assert response.published_at is not None
    assert any(
        isinstance(value, AuditLog) and value.action == "assignment.publish"
        for value in fake_session.added
    )


@pytest.mark.asyncio
async def test_teacher_can_review_only_a_submission_from_an_editable_assignment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal()
    assignment, _lesson = _assignment(principal)
    student = User(
        id=uuid4(),
        email="student@example.test",
        password_hash="unused",
        display_name="Fiktivní student",
    )
    submission = Submission(
        id=uuid4(),
        organization_id=principal.organization_id,
        assignment_id=assignment.id,
        student_user_id=student.id,
        attempt_no=1,
        code="print(1)",
        status="SUBMITTED",
        submitted_at=datetime.now(UTC),
    )
    fake_session = _Session((submission, student.display_name))

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    async def fake_load_assignment(*_args, **kwargs):
        assert kwargs == {"require_edit": True}
        return assignment

    async def fake_notify(*_args, **_kwargs):
        return None

    monkeypatch.setattr(assignment_routes, "db_session", fake_db_session)
    monkeypatch.setattr(assignment_routes, "load_assignment", fake_load_assignment)
    monkeypatch.setattr(assignment_routes, "notify_submission_graded", fake_notify)

    payload = assignment_routes.ReviewSubmissionRequest(
        status="GRADED",
        score_percent=92,
        feedback="Správné řešení.",
    )
    response = await assignment_routes.review_submission(submission.id, payload, principal)

    assert response.status == "GRADED"
    assert response.score_percent == 92
    assert response.feedback == {"message": "Správné řešení."}
    assert response.reviewed_by_user_id == principal.user_id
    assert response.reviewed_at is not None
    assert any(
        isinstance(value, AuditLog) and value.action == "submission.review"
        for value in fake_session.added
    )


@pytest.mark.asyncio
async def test_guessed_submission_is_concealed_when_assignment_is_not_authorized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal()
    assignment, _lesson = _assignment(principal)
    student = User(
        id=uuid4(),
        email="student@example.test",
        password_hash="unused",
        display_name="Fiktivní student",
    )
    submission = Submission(
        id=uuid4(),
        organization_id=principal.organization_id,
        assignment_id=assignment.id,
        student_user_id=student.id,
        attempt_no=1,
        code="print(1)",
        status="SUBMITTED",
        submitted_at=datetime.now(UTC),
    )
    fake_session = _Session((submission, student.display_name))

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    async def deny_assignment(*_args, **_kwargs):
        return None

    monkeypatch.setattr(assignment_routes, "db_session", fake_db_session)
    monkeypatch.setattr(assignment_routes, "load_assignment", deny_assignment)

    payload = assignment_routes.ReviewSubmissionRequest(
        status="RETURNED",
        feedback="Doplň řešení.",
    )
    with pytest.raises(NotFoundError):
        await assignment_routes.review_submission(submission.id, payload, principal)
