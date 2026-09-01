from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from vepna.app import create_app
from vepna.auth import SessionPrincipal
from vepna.auth_deps import get_current_principal
from vepna.config import Settings


def _client_for(role: str) -> TestClient:
    app = create_app(Settings(environment="test"))
    principal = SessionPrincipal(
        uuid4(), uuid4(), uuid4(), role, datetime.now(UTC) + timedelta(hours=1)
    )
    app.dependency_overrides[get_current_principal] = lambda: principal
    return TestClient(app)


def test_student_cannot_create_class_or_course() -> None:
    with _client_for("STUDENT") as client:
        class_result = client.post("/classes", json={"name": "9.A", "academic_year": "2026/2027"})
        course_result = client.post("/courses", json={"title": "Private course"})
    assert class_result.status_code == 403
    assert course_result.status_code == 403


def test_teacher_cannot_create_a_class() -> None:
    with _client_for("TEACHER") as client:
        result = client.post("/classes", json={"name": "9.A", "academic_year": "2026/2027"})
    assert result.status_code == 403


def test_teacher_cannot_manage_class_memberships_or_assignments() -> None:
    class_id = uuid4()
    with _client_for("TEACHER") as client:
        student_result = client.post(
            f"/classes/{class_id}/students", json={"user_id": str(uuid4())}
        )
        teacher_result = client.post(
            f"/classes/{class_id}/teachers", json={"user_id": str(uuid4())}
        )
    assert student_result.status_code == 403
    assert teacher_result.status_code == 403


def test_admin_cannot_submit_as_a_student() -> None:
    with _client_for("SCHOOL_ADMIN") as client:
        result = client.post(f"/assignments/{uuid4()}/submissions", json={"code": "print(1)"})
    assert result.status_code == 403


def test_student_cannot_publish_or_review() -> None:
    with _client_for("STUDENT") as client:
        publish = client.patch(f"/assignments/{uuid4()}/publish")
        review = client.patch(
            f"/submissions/{uuid4()}/review",
            json={"status": "GRADED", "score_percent": 100, "feedback": "Dobře."},
        )
    assert publish.status_code == 403
    assert review.status_code == 403


def test_payload_cannot_escalate_role_or_tenant() -> None:
    with _client_for("SCHOOL_ADMIN") as client:
        result = client.post(
            "/classes",
            json={
                "name": "9.A",
                "academic_year": "2026/2027",
                "organization_id": str(uuid4()),
                "role": "PLATFORM_ADMIN",
            },
        )
    assert result.status_code == 422


def test_missing_session_rejects_domain_route() -> None:
    with TestClient(create_app(Settings(environment="test"))) as client:
        result = client.get("/classes")
        notifications = client.get("/notifications")
    assert result.status_code == 401
    assert notifications.status_code == 401


def test_platform_role_is_denied_by_domain_routes() -> None:
    with _client_for("PLATFORM_ADMIN") as client:
        classes = client.get("/classes")
        courses = client.get("/courses")
    assert classes.status_code == 403
    assert courses.status_code == 403


def test_blank_names_are_rejected_after_trimming() -> None:
    with _client_for("SCHOOL_ADMIN") as client:
        result = client.post("/classes", json={"name": "   ", "academic_year": "2026/2027"})
    assert result.status_code == 422


def test_collection_pagination_is_bounded_before_database_access() -> None:
    with _client_for("SCHOOL_ADMIN") as client:
        too_large = client.get("/classes", params={"limit": 201})
        negative_offset = client.get("/courses", params={"offset": -1})
        too_many_notifications = client.get("/notifications", params={"limit": 51})
    assert too_large.status_code == 422
    assert negative_offset.status_code == 422
    assert too_many_notifications.status_code == 422


def test_lesson_content_is_size_bounded_before_database_access() -> None:
    with _client_for("TEACHER") as client:
        result = client.post(
            f"/courses/{uuid4()}/lessons",
            json={
                "position": 1,
                "title": "Příliš velká lekce",
                "content": {"text": "x" * 70_000},
            },
        )
    assert result.status_code == 422


def test_submission_review_contract_rejects_escalation_and_invalid_scores() -> None:
    submission_id = uuid4()
    with _client_for("TEACHER") as client:
        missing_score = client.patch(
            f"/submissions/{submission_id}/review",
            json={"status": "GRADED", "feedback": "Hotovo."},
        )
        forged_identity = client.patch(
            f"/submissions/{submission_id}/review",
            json={
                "status": "RETURNED",
                "feedback": "Doplň řešení.",
                "reviewed_by_user_id": str(uuid4()),
                "organization_id": str(uuid4()),
                "role": "SCHOOL_ADMIN",
            },
        )
    assert missing_score.status_code == 422
    assert forged_identity.status_code == 422
