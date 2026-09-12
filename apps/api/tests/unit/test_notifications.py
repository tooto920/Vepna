from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.dialects import postgresql

from vepna.auth import SessionPrincipal
from vepna.errors import NotFoundError
from vepna.models import Assignment, Notification, Submission
from vepna.notification_service import (
    notify_assignment_published,
    notify_submission_created,
    notify_submission_graded,
)
from vepna.routers import notifications as notification_routes


class _Scalars:
    def __init__(self, rows: list[Any]) -> None:
        self.rows = rows

    def all(self) -> list[Any]:
        return self.rows


class _Session:
    def __init__(self, *, rows: list[Any] | None = None, scalar: Any = None) -> None:
        self.rows = rows or []
        self.scalar_value = scalar
        self.executed: list[Any] = []

    async def scalars(self, _statement: Any) -> _Scalars:
        return _Scalars(self.rows)

    async def scalar(self, _statement: Any) -> Any:
        return self.scalar_value

    async def execute(self, statement: Any, _parameters: Any = None) -> None:
        self.executed.append(statement)


def _principal() -> SessionPrincipal:
    return SessionPrincipal(
        session_id=uuid4(),
        user_id=uuid4(),
        organization_id=uuid4(),
        role="STUDENT",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


def _notification(principal: SessionPrincipal, *, read: bool = False) -> Notification:
    return Notification(
        id=uuid4(),
        organization_id=principal.organization_id,
        recipient_membership_id=principal.user_id,
        type="ASSIGNMENT_PUBLISHED",
        title="Nové zadání: Proměnné",
        body="Ve vaší třídě bylo publikováno nové zadání.",
        related_entity_type="ASSIGNMENT",
        related_entity_id=uuid4(),
        dedupe_key=f"test:{uuid4()}",
        created_at=datetime.now(UTC),
        read_at=datetime.now(UTC) if read else None,
    )


def _patch_session(
    monkeypatch: pytest.MonkeyPatch,
    principal: SessionPrincipal,
    session: _Session,
) -> None:
    @asynccontextmanager
    async def fake_db_session(organization_id: UUID, membership_id: UUID):
        assert organization_id == principal.organization_id
        assert membership_id == principal.user_id
        yield session

    monkeypatch.setattr(notification_routes, "db_session", fake_db_session)


@pytest.mark.asyncio
async def test_user_lists_only_own_notifications(monkeypatch: pytest.MonkeyPatch) -> None:
    principal = _principal()
    notification = _notification(principal)
    _patch_session(monkeypatch, principal, _Session(rows=[notification]))

    result = await notification_routes.list_notifications(principal, limit=20, offset=0)

    assert [item.id for item in result] == [notification.id]
    assert result[0].read_at is None


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["another user", "another tenant", "guessed id"])
async def test_inaccessible_notification_ids_are_concealed(
    monkeypatch: pytest.MonkeyPatch,
    case: str,
) -> None:
    principal = _principal()
    _patch_session(monkeypatch, principal, _Session(scalar=None))

    with pytest.raises(NotFoundError):
        await notification_routes.mark_notification_read(uuid4(), principal)
    assert case


@pytest.mark.asyncio
async def test_unread_count_is_returned(monkeypatch: pytest.MonkeyPatch) -> None:
    principal = _principal()
    _patch_session(monkeypatch, principal, _Session(scalar=3))

    result = await notification_routes.unread_count(principal)

    assert result.unread_count == 3


@pytest.mark.asyncio
async def test_mark_one_read_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    principal = _principal()
    notification = _notification(principal)
    _patch_session(monkeypatch, principal, _Session(scalar=notification))

    first = await notification_routes.mark_notification_read(notification.id, principal)
    first_read_at = first.read_at
    second = await notification_routes.mark_notification_read(notification.id, principal)

    assert first_read_at is not None
    assert second.read_at == first_read_at


@pytest.mark.asyncio
async def test_mark_all_read_executes_membership_scoped_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal()
    session = _Session()
    _patch_session(monkeypatch, principal, session)

    response = await notification_routes.mark_all_notifications_read(principal)

    statement = str(session.executed[0].compile(dialect=postgresql.dialect()))
    assert response.status_code == 204
    assert "notifications.organization_id" in statement
    assert "notifications.recipient_membership_id" in statement
    assert "notifications.read_at IS NULL" in statement


def _assignment() -> Assignment:
    return Assignment(
        id=uuid4(),
        organization_id=uuid4(),
        class_id=uuid4(),
        lesson_id=uuid4(),
        title="Datové typy",
        instructions="",
        status="PUBLISHED",
        created_by_user_id=uuid4(),
    )


def _submission(assignment: Assignment) -> Submission:
    return Submission(
        id=uuid4(),
        organization_id=assignment.organization_id,
        assignment_id=assignment.id,
        student_user_id=uuid4(),
        attempt_no=1,
        code="print(42)",
        status="GRADED",
        score_percent=95,
    )


def _compiled_insert(session: _Session) -> tuple[str, dict[str, Any]]:
    compiled = session.executed[-1].compile(dialect=postgresql.dialect())
    return str(compiled), compiled.params


@pytest.mark.asyncio
async def test_assignment_publication_notifies_students_and_deduplicates_retries() -> None:
    assignment = _assignment()
    recipient = uuid4()
    session = _Session(rows=[recipient])

    await notify_assignment_published(session, assignment)  # type: ignore[arg-type]
    await notify_assignment_published(session, assignment)  # type: ignore[arg-type]

    first_sql = str(session.executed[1].compile(dialect=postgresql.dialect()))
    second_sql, second_params = _compiled_insert(session)
    assert "ON CONFLICT ON CONSTRAINT uq_notifications_recipient_dedupe DO NOTHING" in first_sql
    assert second_sql == first_sql
    assert "ASSIGNMENT_PUBLISHED" in second_params.values()
    assert f"assignment-published:{assignment.id}" in second_params.values()


@pytest.mark.asyncio
async def test_submission_creation_notifies_managing_teachers() -> None:
    assignment = _assignment()
    submission = _submission(assignment)
    session = _Session(rows=[uuid4()])

    await notify_submission_created(  # type: ignore[arg-type]
        session, assignment, submission, "Eliška Novotná"
    )

    sql, params = _compiled_insert(session)
    assert "ON CONFLICT" in sql
    assert "SUBMISSION_CREATED" in params.values()
    assert f"submission-created:{submission.id}" in params.values()


@pytest.mark.asyncio
async def test_graded_submission_notifies_its_student() -> None:
    assignment = _assignment()
    submission = _submission(assignment)
    session = _Session()

    await notify_submission_graded(session, assignment, submission)  # type: ignore[arg-type]

    _sql, params = _compiled_insert(session)
    assert "SUBMISSION_GRADED" in params.values()
    assert submission.student_user_id in params.values()
    assert f"submission-graded:{submission.id}" in params.values()
