from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from vepna.app import create_app
from vepna.auth import SessionPrincipal, hash_password
from vepna.auth_deps import get_current_principal
from vepna.config import Settings
from vepna.models import Membership, Organization, User
from vepna.routers import auth as auth_router


class _FakeResult:
    def __init__(self, row: tuple[User, Membership] | None) -> None:
        self._row = row

    def one_or_none(self) -> tuple[User, Membership] | None:
        return self._row


class _FakeSession:
    def __init__(self, organization: Organization, user: User, membership: Membership) -> None:
        self.organization = organization
        self.user = user
        self.membership = membership
        self.added: object | None = None

    async def scalar(self, _statement: object) -> Organization:
        return self.organization

    async def execute(self, _statement: object) -> _FakeResult:
        return _FakeResult((self.user, self.membership))

    def add(self, value: object) -> None:
        self.added = value

    async def flush(self) -> None:
        return None


def _client() -> TestClient:
    return TestClient(create_app(Settings(environment="test")))


def test_protected_me_endpoint_rejects_missing_cookie_without_database_call() -> None:
    with _client() as client:
        result = client.get("/auth/me")
    assert result.status_code == 401
    assert result.json()["error"]["message"] == "Neplatné přihlašovací údaje."


def test_protected_me_endpoint_rejects_oversized_cookie_before_lookup() -> None:
    with _client() as client:
        client.cookies.set("vepna_session", "x" * 513)
        result = client.get("/auth/me")
    assert result.status_code == 401


def test_me_endpoint_returns_server_derived_identity() -> None:
    app = create_app(Settings(environment="test"))
    expires_at = datetime.now(UTC) + timedelta(hours=1)
    principal = SessionPrincipal(uuid4(), uuid4(), uuid4(), "TEACHER", expires_at)
    app.dependency_overrides[get_current_principal] = lambda: principal
    with TestClient(app) as client:
        result = client.get("/auth/me")
    assert result.status_code == 200
    assert result.json() == {
        "user_id": str(principal.user_id),
        "organization_id": str(principal.organization_id),
        "role": "TEACHER",
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
    }


def test_student_cannot_list_organization_members() -> None:
    app = create_app(Settings(environment="test"))
    principal = SessionPrincipal(
        uuid4(), uuid4(), uuid4(), "STUDENT", datetime.now(UTC) + timedelta(hours=1)
    )
    app.dependency_overrides[get_current_principal] = lambda: principal
    with TestClient(app) as client:
        result = client.get("/orgs/current/members")
    assert result.status_code == 403


def test_login_rejects_client_supplied_authorization_fields() -> None:
    with _client() as client:
        result = client.post(
            "/auth/login",
            json={
                "email": "student@example.com",
                "password": "secret",
                "organization_slug": "school-a",
                "role": "SCHOOL_ADMIN",
                "organization_id": str(uuid4()),
            },
        )
    assert result.status_code == 422


def test_login_creates_opaque_cookie_and_returns_membership_role(monkeypatch) -> None:
    organization = Organization(id=uuid4(), name="School A", slug="school-a", status="ACTIVE")
    user = User(
        id=uuid4(),
        email="student@example.com",
        password_hash=hash_password("secret"),
        display_name="Student",
        is_active=True,
    )
    membership = Membership(
        organization_id=organization.id,
        user_id=user.id,
        role="STUDENT",
        is_active=True,
    )
    fake_session = _FakeSession(organization, user, membership)

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    monkeypatch.setattr(auth_router, "db_session", fake_db_session)
    with _client() as client:
        result = client.post(
            "/auth/login",
            json={
                "email": " STUDENT@EXAMPLE.COM ",
                "password": "secret",
                "organization_slug": "school-a",
            },
        )
    assert result.status_code == 200
    assert result.json()["role"] == "STUDENT"
    assert "vepna_session=" in result.headers["set-cookie"]
    assert fake_session.added is not None


def test_login_wrong_password_is_generic_and_does_not_set_cookie(monkeypatch) -> None:
    organization = Organization(id=uuid4(), name="School A", slug="school-a", status="ACTIVE")
    user = User(
        id=uuid4(),
        email="student@example.com",
        password_hash=hash_password("secret"),
        display_name="Student",
        is_active=True,
    )
    membership = Membership(
        organization_id=organization.id,
        user_id=user.id,
        role="STUDENT",
        is_active=True,
    )

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield _FakeSession(organization, user, membership)

    monkeypatch.setattr(auth_router, "db_session", fake_db_session)
    with _client() as client:
        result = client.post(
            "/auth/login",
            json={
                "email": "student@example.com",
                "password": "wrong",
                "organization_slug": "school-a",
            },
        )
    assert result.status_code == 401
    assert result.json()["error"]["message"] == "Neplatné přihlašovací údaje."
    assert "set-cookie" not in result.headers


def test_cookie_authenticated_mutation_rejects_foreign_origin() -> None:
    app = create_app(Settings(environment="test", cors_origins=["http://localhost:3000"]))
    with TestClient(app) as client:
        client.cookies.set("vepna_session", "opaque-session")
        result = client.post(
            "/auth/login",
            headers={"Origin": "https://evil.example"},
            json={
                "email": "student@example.com",
                "password": "secret",
                "organization_slug": "school-a",
            },
        )
    assert result.status_code == 403
    assert result.json()["error"]["code"] == "CSRFOriginError"
