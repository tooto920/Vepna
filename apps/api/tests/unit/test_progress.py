"""Progress semantics and authorization boundaries."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from vepna.app import create_app
from vepna.auth import SessionPrincipal
from vepna.auth_deps import get_current_principal
from vepna.config import Settings
from vepna.progress_service import summarize_progress


def _client_for(role: str) -> TestClient:
    app = create_app(Settings(environment="test"))
    principal = SessionPrincipal(
        uuid4(), uuid4(), uuid4(), role, datetime.now(UTC) + timedelta(hours=1)
    )
    app.dependency_overrides[get_current_principal] = lambda: principal
    return TestClient(app)


def test_progress_is_empty_without_available_assignments() -> None:
    summary = summarize_progress([], [])

    assert summary.total == 0
    assert summary.completion_percent == 0
    assert summary.average_score_percent is None


def test_progress_separates_work_completion_from_grading_turnaround() -> None:
    summary = summarize_progress(
        [None, "SUBMITTED", "RETURNED", "GRADED"],
        [None, None, None, 91],
    )

    assert summary.total == 4
    assert summary.submitted == 3
    assert summary.graded == 1
    assert summary.awaiting_grading == 1
    assert summary.returned == 1
    assert summary.missing == 1
    assert summary.completion_percent == 75
    assert summary.average_score_percent == 91


def test_progress_average_excludes_missing_and_ungraded_work() -> None:
    summary = summarize_progress(
        [None, "SUBMITTED", "GRADED", "GRADED"],
        [None, None, 80, 95],
    )

    assert summary.average_score_percent == 88


def test_only_students_can_read_personal_progress() -> None:
    with _client_for("TEACHER") as teacher:
        result = teacher.get("/progress/me")
    assert result.status_code == 403


def test_students_cannot_read_teacher_class_insights() -> None:
    with _client_for("STUDENT") as student:
        insights = student.get(f"/classes/{uuid4()}/insights")
        submissions = student.get(f"/classes/{uuid4()}/submissions")
    assert insights.status_code == 403
    assert submissions.status_code == 403


def test_progress_collection_filters_are_bounded_before_database_access() -> None:
    class_id = uuid4()
    with _client_for("TEACHER") as teacher:
        too_many = teacher.get(f"/classes/{class_id}/submissions", params={"limit": 201})
        long_search = teacher.get(f"/classes/{class_id}/submissions", params={"q": "x" * 101})
        invalid_state = teacher.get(
            f"/classes/{class_id}/submissions", params={"status": "MISSING"}
        )
    assert too_many.status_code == 422
    assert long_search.status_code == 422
    assert invalid_state.status_code == 422
