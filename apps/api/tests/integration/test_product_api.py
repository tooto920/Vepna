"""Real FastAPI → PostgreSQL workflow using opaque cookies, CSRF and RLS."""

import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from vepna import db, rate_limit
from vepna.app import create_app
from vepna.auth import hash_session_token
from vepna.config import Settings, get_settings

pytestmark = pytest.mark.integration

_DEMO_EMAILS = (
    "admin@demo.vepna.local",
    "teacher@demo.vepna.local",
    "student@demo.vepna.local",
    "student2@demo.vepna.local",
)


async def _clear_workflow_login_keys(redis_url: str) -> None:
    """Isolate repeated runs without weakening or flushing shared rate limits."""
    client = Redis.from_url(redis_url, decode_responses=True)
    keys = ["vepna:ratelimit:login:ip:testclient"]
    keys.extend(rate_limit._account_key(email) for email in _DEMO_EMAILS)
    try:
        await client.delete(*keys)
    finally:
        await client.aclose()


def _csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("vepna_csrf")
    assert token
    return {"Origin": "http://localhost:3000", "X-CSRF-Token": token}


def _login(client: TestClient, email: str, password: str) -> dict[str, object]:
    response = client.post(
        "/auth/login",
        headers={"Origin": "http://localhost:3000"},
        json={
            "email": email,
            "password": password,
            "organization_slug": "vepna-demo",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_real_api_product_workflow(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime_url = os.environ.get("VEPNA_TEST_DATABASE_URL")
    migration_url = os.environ.get("MIGRATE_DATABASE_URL")
    redis_url = os.environ.get("VEPNA_REDIS_URL")
    password = os.environ.get("VEPNA_DEV_SEED_PASSWORD")
    if not runtime_url or not migration_url or not redis_url or not password:
        pytest.skip(
            "VEPNA_TEST_DATABASE_URL, MIGRATE_DATABASE_URL, VEPNA_REDIS_URL and "
            "VEPNA_DEV_SEED_PASSWORD are required"
        )

    monkeypatch.setenv("VEPNA_ENVIRONMENT", "test")
    monkeypatch.setenv("VEPNA_DATABASE_URL", runtime_url)
    monkeypatch.setenv("VEPNA_DEV_SEED_PASSWORD", password)
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._get_sessionmaker.cache_clear()

    from scripts.seed_dev import seed

    await seed()

    settings = Settings(environment="test", database_url=runtime_url)
    app = create_app(settings)
    suffix = uuid4().hex[:10]
    course_id: str | None = None
    tutor_conversation_id: str | None = None
    student_notification_id: str | None = None
    organization_id: str | None = None
    await _clear_workflow_login_keys(redis_url)
    try:
        with TestClient(app) as admin:
            admin_actor = _login(admin, "admin@demo.vepna.local", password)
            organization_id = str(admin_actor["organization_id"])
            classes = admin.get("/classes")
            members = admin.get("/orgs/current/members")
            assert classes.status_code == 200
            assert any(item["name"] == "1.A" for item in classes.json())
            assert members.status_code == 200
            assert {item["role"] for item in members.json()} >= {
                "SCHOOL_ADMIN",
                "TEACHER",
                "STUDENT",
            }
            class_id = next(item["id"] for item in classes.json() if item["name"] == "1.A")

        with TestClient(app) as teacher:
            _login(teacher, "teacher@demo.vepna.local", password)
            initial_insights = teacher.get(f"/classes/{class_id}/insights")
            assert initial_insights.status_code == 200, initial_insights.text
            assert initial_insights.json()["student_count"] == 3
            assert initial_insights.json()["published_assignment_count"] >= 2
            course = teacher.post(
                "/courses",
                headers=_csrf_headers(teacher),
                json={"title": f"Integrační kurz {suffix}", "description": "Real API test"},
            )
            assert course.status_code == 201, course.text
            course_id = course.json()["id"]
            lesson = teacher.post(
                f"/courses/{course_id}/lessons",
                headers=_csrf_headers(teacher),
                json={
                    "position": 1,
                    "title": f"Integrační lekce {suffix}",
                    "summary": "Ověření skutečné databázové cesty.",
                    "content": {"blocks": [{"kind": "text", "text": "Obsah"}]},
                    "estimated_minutes": 15,
                },
            )
            assert lesson.status_code == 201, lesson.text
            assignment = teacher.post(
                f"/classes/{class_id}/assignments",
                headers=_csrf_headers(teacher),
                json={
                    "lesson_id": lesson.json()["id"],
                    "title": f"Integrační úloha {suffix}",
                    "instructions": "Vypiš číslo 42.",
                },
            )
            assert assignment.status_code == 201, assignment.text
            assert assignment.json()["status"] == "DRAFT"
            assignment_id = assignment.json()["id"]
            published = teacher.patch(
                f"/assignments/{assignment_id}/publish",
                headers=_csrf_headers(teacher),
            )
            assert published.status_code == 200, published.text
            assert published.json()["status"] == "PUBLISHED"
            published_again = teacher.patch(
                f"/assignments/{assignment_id}/publish",
                headers=_csrf_headers(teacher),
            )
            assert published_again.status_code == 200, published_again.text

        with TestClient(app) as student:
            _login(student, "student@demo.vepna.local", password)
            visible = student.get(f"/classes/{class_id}/assignments")
            assert visible.status_code == 200
            assert assignment_id in {item["id"] for item in visible.json()}
            assignment_view = next(item for item in visible.json() if item["id"] == assignment_id)
            assert assignment_view["student_state"] == "NOT_SUBMITTED"
            assert assignment_view["course_id"] == course_id
            missing_filter = student.get(
                f"/classes/{class_id}/assignments",
                params={"state": "NOT_SUBMITTED", "q": suffix, "course_id": course_id},
            )
            assert missing_filter.status_code == 200
            assert [item["id"] for item in missing_filter.json()] == [assignment_id]
            before_submission = student.get("/progress/me")
            assert before_submission.status_code == 200, before_submission.text
            before_progress = before_submission.json()
            forged_student_selector = student.get(
                "/progress/me", params={"student_user_id": str(uuid4())}
            )
            assert forged_student_selector.status_code == 200
            assert forged_student_selector.json() == before_submission.json()
            student_notifications = student.get("/notifications")
            assert student_notifications.status_code == 200
            publication_notifications = [
                item
                for item in student_notifications.json()
                if item["type"] == "ASSIGNMENT_PUBLISHED"
                and item["related_entity_id"] == assignment_id
            ]
            assert len(publication_notifications) == 1
            student_notification_id = publication_notifications[0]["id"]
            unread = student.get("/notifications/unread-count")
            assert unread.status_code == 200
            assert unread.json()["unread_count"] >= 1
            missing_notification_csrf = student.patch(
                f"/notifications/{student_notification_id}/read",
                headers={"Origin": "http://localhost:3000"},
            )
            assert missing_notification_csrf.status_code == 403
            marked = student.patch(
                f"/notifications/{student_notification_id}/read",
                headers=_csrf_headers(student),
            )
            assert marked.status_code == 200
            assert marked.json()["read_at"] is not None
            forbidden_admin = student.post(
                "/classes",
                headers=_csrf_headers(student),
                json={"name": "Eskalace", "academic_year": "2026/2027"},
            )
            assert forbidden_admin.status_code == 403
            guessed = student.get(f"/assignments/{uuid4()}")
            assert guessed.status_code == 404
            missing_csrf = student.post(
                f"/assignments/{assignment_id}/submissions",
                headers={"Origin": "http://localhost:3000"},
                json={"code": "print('csrf bypass')"},
            )
            assert missing_csrf.status_code == 403
            submission = student.post(
                f"/assignments/{assignment_id}/submissions",
                headers=_csrf_headers(student),
                json={"code": "print(42)"},
            )
            assert submission.status_code == 201, submission.text
            submission_id = submission.json()["id"]
            after_submission = student.get("/progress/me")
            assert after_submission.status_code == 200
            assert after_submission.json()["summary"]["awaiting_grading"] >= 1
            assert (
                after_submission.json()["summary"]["submitted_assignments"]
                == before_progress["summary"]["submitted_assignments"] + 1
            )
            assert (
                after_submission.json()["summary"]["missing_assignments"]
                == before_progress["summary"]["missing_assignments"] - 1
            )
            forged_review = student.patch(
                f"/submissions/{submission_id}/review",
                headers=_csrf_headers(student),
                json={"status": "GRADED", "score_percent": 100, "feedback": "forged"},
            )
            assert forged_review.status_code == 403
            tutor_conversation = student.post(
                "/ai/conversations",
                headers=_csrf_headers(student),
                json={
                    "title": "Soukromá konzultace",
                    "assignment_id": assignment_id,
                },
            )
            assert tutor_conversation.status_code == 201, tutor_conversation.text
            tutor_conversation_id = tutor_conversation.json()["id"]

        with TestClient(app) as other_student:
            _login(other_student, "student2@demo.vepna.local", password)
            other_progress = other_student.get("/progress/me")
            assert other_progress.status_code == 200
            assert all(
                result["assignment_id"] != assignment_id
                for result in other_progress.json()["recent_results"]
            )
            guessed_tutor_history = other_student.get(
                f"/ai/conversations/{tutor_conversation_id}/messages"
            )
            assert guessed_tutor_history.status_code == 404
            guessed_notification = other_student.patch(
                f"/notifications/{student_notification_id}/read",
                headers=_csrf_headers(other_student),
            )
            assert guessed_notification.status_code == 404

        with TestClient(app) as teacher:
            _login(teacher, "teacher@demo.vepna.local", password)
            class_submissions = teacher.get(
                f"/classes/{class_id}/submissions",
                params={"q": suffix, "course_id": course_id, "status": "SUBMITTED"},
            )
            assert class_submissions.status_code == 200, class_submissions.text
            assert [item["submission_id"] for item in class_submissions.json()] == [submission_id]
            guessed_class_insights = teacher.get(f"/classes/{uuid4()}/insights")
            assert guessed_class_insights.status_code == 404
            submissions = teacher.get(f"/assignments/{assignment_id}/submissions")
            assert submissions.status_code == 200
            assert submission_id in {item["id"] for item in submissions.json()}
            teacher_notifications = teacher.get("/notifications")
            assert teacher_notifications.status_code == 200
            assert any(
                item["type"] == "SUBMISSION_CREATED" and item["related_entity_id"] == assignment_id
                for item in teacher_notifications.json()
            )
            reviewed = teacher.patch(
                f"/submissions/{submission_id}/review",
                headers=_csrf_headers(teacher),
                json={
                    "status": "GRADED",
                    "score_percent": 94,
                    "feedback": "Správně a stručně.",
                },
            )
            assert reviewed.status_code == 200, reviewed.text
            assert reviewed.json()["score_percent"] == 94
            insights = teacher.get(f"/classes/{class_id}/insights")
            assert insights.status_code == 200, insights.text
            assignment_insight = next(
                item
                for item in insights.json()["assignments"]
                if item["assignment_id"] == assignment_id
            )
            assert assignment_insight["submitted_count"] == 1
            assert assignment_insight["graded_count"] == 1
            assert assignment_insight["missing_count"] == 2

        with TestClient(app) as student:
            _login(student, "student@demo.vepna.local", password)
            result = student.get(f"/assignments/{assignment_id}/submissions")
            assert result.status_code == 200
            reviewed_submission = next(
                item for item in result.json() if item["id"] == submission_id
            )
            assert reviewed_submission["status"] == "GRADED"
            assert reviewed_submission["feedback"] == {"message": "Správně a stručně."}
            progress = student.get("/progress/me")
            assert progress.status_code == 200, progress.text
            recent_result = next(
                item
                for item in progress.json()["recent_results"]
                if item["assignment_id"] == assignment_id
            )
            assert recent_result["score_percent"] == 94
            assert recent_result["feedback"] == "Správně a stručně."
            graded_notifications = student.get("/notifications")
            assert graded_notifications.status_code == 200
            assert any(
                item["type"] == "SUBMISSION_GRADED" and item["related_entity_id"] == assignment_id
                for item in graded_notifications.json()
            )
            read_all = student.post(
                "/notifications/read-all",
                headers=_csrf_headers(student),
            )
            assert read_all.status_code == 204
            assert student.get("/notifications/unread-count").json() == {"unread_count": 0}

        security_engine = create_async_engine(migration_url, pool_pre_ping=True)
        try:
            with TestClient(app) as expired_client:
                _login(expired_client, "admin@demo.vepna.local", password)
                expired_hash = hash_session_token(expired_client.cookies.get("vepna_session") or "")
                async with security_engine.begin() as connection:
                    await connection.execute(
                        text(
                            "UPDATE sessions SET expires_at = now() - interval '1 second' "
                            "WHERE token_hash = :token_hash"
                        ),
                        {"token_hash": expired_hash},
                    )
                assert expired_client.get("/auth/me").status_code == 401

            with TestClient(app) as revoked_client:
                _login(revoked_client, "admin@demo.vepna.local", password)
                revoked_hash = hash_session_token(revoked_client.cookies.get("vepna_session") or "")
                async with security_engine.begin() as connection:
                    await connection.execute(
                        text(
                            "UPDATE sessions SET revoked_at = now() "
                            "WHERE token_hash = :token_hash"
                        ),
                        {"token_hash": revoked_hash},
                    )
                assert revoked_client.get("/auth/me").status_code == 401
        finally:
            await security_engine.dispose()
    finally:
        await _clear_workflow_login_keys(redis_url)
        await db.dispose_engine()
        db.get_engine.cache_clear()
        db._get_sessionmaker.cache_clear()
        get_settings.cache_clear()
        if course_id and organization_id:
            cleanup_engine = create_async_engine(migration_url, pool_pre_ping=True)
            try:
                async with cleanup_engine.begin() as connection:
                    await connection.execute(
                        text("SELECT set_config('app.org_id', :org_id, true)"),
                        {"org_id": organization_id},
                    )
                    await connection.execute(
                        text("DELETE FROM ai_conversations WHERE id = :conversation_id"),
                        {"conversation_id": tutor_conversation_id},
                    )
                    await connection.execute(
                        text(
                            "DELETE FROM notifications WHERE related_entity_id IN "
                            "(SELECT id FROM assignments WHERE lesson_id IN "
                            "(SELECT id FROM lessons WHERE course_id = :course_id))"
                        ),
                        {"course_id": course_id},
                    )
                    await connection.execute(
                        text("DELETE FROM courses WHERE id = :course_id"),
                        {"course_id": course_id},
                    )
            finally:
                await cleanup_engine.dispose()
