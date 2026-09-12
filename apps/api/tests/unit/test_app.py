"""API assembly: ops endpoints, error envelope shape, production hardening.

Unit-level only — /readyz degrades gracefully without a live database.
"""

from fastapi.testclient import TestClient

from vepna.app import create_app
from vepna.config import Settings


def make_client(**overrides: object) -> TestClient:
    if overrides.get("environment") == "production":
        overrides = {
            "database_url": (
                "postgresql+psycopg://vepna_app:strong-test-password@localhost:5432/vepna"
            ),
            "cors_origins": ["https://app.example.test"],
            "ai_provider": "ollama",
            "email_provider": "smtp",
            "email_public_origin": "https://app.example.test",
            "email_smtp_host": "smtp.example.test",
            "email_smtp_starttls": True,
            "mfa_encryption_key": "MsEfA6jMvX1bTScImVHr6OoZsIu9tJsKu914pjruTOg=",
            "platform_webauthn_rp_id": "example.test",
            "platform_webauthn_origins": ["https://app.example.test"],
            **overrides,
        }
    settings = Settings(**overrides)  # type: ignore[arg-type]
    return TestClient(create_app(settings))


def test_healthz_is_always_available() -> None:
    with make_client() as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == (
        "default-src 'none'; frame-ancestors 'none'"
    )


def test_readyz_degrades_without_database() -> None:
    # No Postgres in unit environment → readiness must report degraded (503),
    # never crash — AI/platform isolation principle.
    with make_client() as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": False}


def test_metrics_endpoint_exposes_prometheus_counters() -> None:
    with make_client() as client:
        client.get("/healthz")
        response = client.get("/metrics")
    assert response.status_code == 200
    assert "vepna_http_requests_total" in response.text


def test_unknown_route_returns_error_envelope() -> None:
    with make_client() as client:
        response = client.get("/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert set(body["error"]) >= {"code", "message", "trace_id"}


def test_docs_disabled_in_production() -> None:
    with make_client(environment="production") as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        # Ops endpoints stay available for infrastructure probes.
        assert client.get("/healthz").status_code == 200
        assert client.get("/healthz").headers["strict-transport-security"].startswith("max-age=")


def test_production_metrics_are_concealed_without_bearer_token() -> None:
    token = "metrics-test-secret-with-at-least-32-characters"
    with make_client(environment="production", metrics_token=token) as client:
        assert client.get("/metrics").status_code == 404
        assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 404
        allowed = client.get(
            "/metrics",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert allowed.status_code == 200
    assert "vepna_http_requests_total" in allowed.text


def test_openapi_exposes_the_first_vertical_slice() -> None:
    with make_client() as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/classes" in paths
    assert "/courses/{course_id}/lessons" in paths
    assert "/assignments/{assignment_id}/submissions" in paths
    assert "/assignments/{assignment_id}/publish" in paths
    assert "/submissions/{submission_id}/review" in paths
    assert "/ai/status" in paths
    assert "/ai/conversations/{conversation_id}/messages" in paths
    assert "/platform/access" in paths
    assert "/platform/elevate" in paths
    assert "/platform/actions/apply" in paths


def test_invalid_request_id_is_replaced() -> None:
    with make_client() as client:
        response = client.get("/healthz", headers={"X-Request-ID": "bad request"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] != "bad request"


def test_validation_errors_are_safe_and_structured() -> None:
    with make_client() as client:
        response = client.post("/healthz")  # GET-only route hit with POST
    assert response.status_code == 405
    assert "error" in response.json()
