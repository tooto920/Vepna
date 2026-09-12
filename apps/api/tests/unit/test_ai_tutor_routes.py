from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from vepna.app import create_app
from vepna.auth import SessionPrincipal
from vepna.auth_deps import get_current_principal
from vepna.config import Settings


def _client_for(role: str) -> TestClient:
    app = create_app(Settings(environment="test", ai_enabled=False))
    principal = SessionPrincipal(
        uuid4(),
        uuid4(),
        uuid4(),
        role,
        datetime.now(UTC) + timedelta(hours=1),
    )
    app.dependency_overrides[get_current_principal] = lambda: principal
    return TestClient(app)


def test_missing_session_rejects_tutor_status_and_history() -> None:
    with TestClient(create_app(Settings(environment="test"))) as client:
        status_result = client.get("/ai/status")
        history_result = client.get("/ai/conversations")
    assert status_result.status_code == 401
    assert history_result.status_code == 401


def test_platform_admin_is_denied_by_default() -> None:
    with _client_for("PLATFORM_ADMIN") as client:
        result = client.get("/ai/status")
    assert result.status_code == 403


def test_disabled_tutor_reports_graceful_status_without_provider_access() -> None:
    with _client_for("STUDENT") as client:
        result = client.get("/ai/status")
    assert result.status_code == 200
    assert result.json() == {
        "state": "disabled",
        "available": False,
        "message": "AI Tutor není v tomto prostředí zapnutý.",
        "provider": None,
        "model": None,
        "model_available": None,
        "latency_ms": None,
        "last_success_at": None,
    }


def test_conversation_contract_rejects_forged_identity_and_role() -> None:
    with _client_for("STUDENT") as client:
        result = client.post(
            "/ai/conversations",
            json={
                "title": "Pokus o eskalaci",
                "organization_id": str(uuid4()),
                "owner_user_id": str(uuid4()),
                "role": "SCHOOL_ADMIN",
            },
        )
    assert result.status_code == 422


def test_tutor_message_contract_rejects_forged_user_and_oversized_input() -> None:
    with _client_for("STUDENT") as client:
        forged = client.post(
            f"/ai/conversations/{uuid4()}/messages",
            json={"content": "Pomoc", "user_id": str(uuid4())},
        )
        oversized = client.post(
            f"/ai/conversations/{uuid4()}/messages",
            json={"content": "x" * 2001},
        )
    assert forged.status_code == 422
    assert oversized.status_code == 422
