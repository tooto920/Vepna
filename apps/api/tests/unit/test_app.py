"""API assembly: ops endpoints, error envelope shape, production hardening.

Unit-level only — /readyz degrades gracefully without a live database.
"""

from fastapi.testclient import TestClient

from vepna.app import create_app
from vepna.config import Settings


def make_client(**overrides: object) -> TestClient:
    settings = Settings(**overrides)  # type: ignore[arg-type]
    return TestClient(create_app(settings))


def test_healthz_is_always_available() -> None:
    with make_client() as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]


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


def test_validation_errors_are_safe_and_structured() -> None:
    with make_client() as client:
        response = client.post("/healthz")  # GET-only route hit with POST
    assert response.status_code == 405
    assert "error" in response.json()
