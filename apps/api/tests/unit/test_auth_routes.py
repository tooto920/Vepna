from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from vepna.app import create_app
from vepna.auth import AuthenticatedPrincipal, SessionPrincipal, hash_password
from vepna.auth_deps import get_authenticated_principal, get_current_principal
from vepna.config import Settings
from vepna.errors import AuthenticationError
from vepna.models import (
    AuditLog,
    AuthSession,
    Membership,
    Organization,
    PlatformAuditEvent,
    User,
)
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
        self.added: list[object] = []

    async def scalar(self, _statement: object) -> Organization:
        return self.organization

    async def execute(self, _statement: object) -> _FakeResult:
        return _FakeResult((self.user, self.membership))

    def add(self, value: object) -> None:
        self.added.append(value)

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
    app.dependency_overrides[get_authenticated_principal] = lambda: principal
    with TestClient(app) as client:
        result = client.get("/auth/me")
    assert result.status_code == 200
    assert result.json() == {
        "user_id": str(principal.user_id),
        "organization_id": str(principal.organization_id),
        "role": "TEACHER",
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        "platform_operator": False,
    }


def test_platform_only_identity_can_use_own_account_without_tenant_context(monkeypatch) -> None:
    app = create_app(Settings(environment="test"))
    principal = AuthenticatedPrincipal(
        uuid4(),
        uuid4(),
        None,
        None,
        datetime.now(UTC) + timedelta(hours=1),
        platform_operator=True,
    )
    user = User(
        id=principal.user_id,
        email="operator@example.test",
        password_hash=hash_password("not-a-real-production-password"),
        display_name="Platform Operator",
    )
    captured: dict[str, object] = {}

    class AccountSession:
        async def scalar(self, _statement: object) -> User:
            return user

    @asynccontextmanager
    async def fake_db_session(*args: object, **kwargs: object):
        captured["args"] = args
        captured["kwargs"] = kwargs
        yield AccountSession()

    app.dependency_overrides[get_authenticated_principal] = lambda: principal
    monkeypatch.setattr(auth_router, "db_session", fake_db_session)
    with TestClient(app) as client:
        result = client.get("/auth/account")
    assert result.status_code == 200
    assert result.json()["role"] is None
    assert captured["kwargs"] == {"platform_operator_id": principal.user_id}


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
    async def fake_db_session(*_args: object, **_kwargs: object):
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
    set_cookie_headers = result.headers.get_list("set-cookie")
    session_cookie = next(value for value in set_cookie_headers if "vepna_session=" in value)
    csrf_cookie = next(value for value in set_cookie_headers if "vepna_csrf=" in value)
    organization_cookie = next(value for value in set_cookie_headers if "vepna_org=" in value)
    assert "HttpOnly" in session_cookie
    assert "HttpOnly" not in csrf_cookie
    assert "SameSite=strict" in csrf_cookie
    assert "HttpOnly" in organization_cookie
    assert str(organization.id) in organization_cookie
    created_session = next(value for value in fake_session.added if isinstance(value, AuthSession))
    assert len(created_session.token_hash) == 32
    assert len(created_session.csrf_token_hash) == 32
    assert created_session.token_hash != created_session.csrf_token_hash
    assert any(isinstance(value, AuditLog) for value in fake_session.added)


def test_platform_login_creates_membership_free_session_and_selector(monkeypatch) -> None:
    user = User(
        id=uuid4(),
        email="operator@example.test",
        password_hash=hash_password("local-test-password"),
        display_name="Platform Operator",
        is_active=True,
    )

    class LookupSession:
        async def scalar(self, _statement: object) -> User:
            return user

    class WriteSession:
        def __init__(self) -> None:
            self.added: list[object] = []

        def add(self, value: object) -> None:
            self.added.append(value)

        async def flush(self) -> None:
            return None

    write_session = WriteSession()
    invocations = 0

    @asynccontextmanager
    async def fake_db_session(*_args: object, **_kwargs: object):
        nonlocal invocations
        invocations += 1
        yield LookupSession() if invocations == 1 else write_session

    monkeypatch.setattr(auth_router, "db_session", fake_db_session)
    with _client() as client:
        result = client.post(
            "/auth/login",
            json={"email": "operator@example.test", "password": "local-test-password"},
        )

    assert result.status_code == 200
    assert result.json()["organization_id"] is None
    assert result.json()["role"] is None
    assert result.json()["platform_operator"] is True
    session = next(item for item in write_session.added if isinstance(item, AuthSession))
    assert session.organization_id is None
    assert any(isinstance(item, PlatformAuditEvent) for item in write_session.added)
    selector = next(
        value for value in result.headers.get_list("set-cookie") if "vepna_platform_user=" in value
    )
    assert "HttpOnly" in selector
    assert str(user.id) in selector


def test_platform_login_failure_is_generic_and_audited(monkeypatch) -> None:
    user = User(
        id=uuid4(),
        email="operator@example.test",
        password_hash=hash_password("local-test-password"),
        display_name="Platform Operator",
        is_active=True,
    )

    class LookupSession:
        async def scalar(self, _statement: object) -> User:
            return user

    class AuditSession:
        def __init__(self) -> None:
            self.added: list[object] = []

        def add(self, value: object) -> None:
            self.added.append(value)

    audit_session = AuditSession()
    invocations = 0

    @asynccontextmanager
    async def fake_db_session(*_args: object, **_kwargs: object):
        nonlocal invocations
        invocations += 1
        yield LookupSession() if invocations == 1 else audit_session

    monkeypatch.setattr(auth_router, "db_session", fake_db_session)
    with _client() as client:
        result = client.post(
            "/auth/login",
            json={"email": "operator@example.test", "password": "wrong-password"},
        )

    assert result.status_code == 401
    assert result.json()["error"]["message"] == "Neplatné přihlašovací údaje."
    assert not any("vepna_session=" in item for item in result.headers.get_list("set-cookie"))
    event = next(item for item in audit_session.added if isinstance(item, PlatformAuditEvent))
    assert event.action == "auth.platform_login_failed"
    assert event.success is False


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


def test_valid_password_for_forced_reset_never_creates_a_session(monkeypatch) -> None:
    organization = Organization(id=uuid4(), name="School A", slug="school-a", status="ACTIVE")
    user = User(
        id=uuid4(),
        email="student@example.com",
        password_hash=hash_password("secret"),
        display_name="Student",
        is_active=True,
        must_change_password=True,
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
                "email": "student@example.com",
                "password": "secret",
                "organization_slug": "school-a",
            },
        )
    assert result.status_code == 403
    assert result.json()["error"]["code"] == "PasswordResetRequiredError"
    assert "set-cookie" not in result.headers
    assert not any(isinstance(value, AuthSession) for value in fake_session.added)


def test_password_reset_request_is_anti_enumerating(monkeypatch) -> None:
    processed: list[str] = []

    async def fake_process(*, email: str) -> None:
        processed.append(email)

    monkeypatch.setattr(auth_router, "process_password_reset_request", fake_process)
    with _client() as client:
        real = client.post("/auth/password-reset/request", json={"email": "student@example.com"})
        missing = client.post("/auth/password-reset/request", json={"email": "unknown@example.com"})
    assert real.status_code == missing.status_code == 202
    assert real.json() == missing.json()
    assert processed == ["student@example.com", "unknown@example.com"]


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
    assert result.json()["error"]["trace_id"]
    assert result.headers["x-request-id"]
    assert result.headers["x-content-type-options"] == "nosniff"


def test_login_rejects_foreign_browser_origin_without_an_existing_session() -> None:
    app = create_app(Settings(environment="test", cors_origins=["http://localhost:3000"]))
    with TestClient(app) as client:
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


def test_cookie_authenticated_mutation_rejects_missing_csrf_token() -> None:
    app = create_app(Settings(environment="test", cors_origins=["http://localhost:3000"]))
    with TestClient(app) as client:
        client.cookies.set("vepna_session", "opaque-session")
        result = client.post("/auth/logout", headers={"Origin": "http://localhost:3000"})
    assert result.status_code == 403
    assert result.json()["error"]["code"] == "CSRFTokenError"


def test_cookie_authenticated_mutation_rejects_forged_csrf_token() -> None:
    app = create_app(Settings(environment="test", cors_origins=["http://localhost:3000"]))
    with TestClient(app) as client:
        client.cookies.set("vepna_session", "opaque-session")
        client.cookies.set("vepna_csrf", "a" * 43)
        result = client.post(
            "/auth/logout",
            headers={"Origin": "http://localhost:3000", "X-CSRF-Token": "b" * 43},
        )
    assert result.status_code == 403
    assert result.json()["error"]["code"] == "CSRFTokenError"


def test_valid_csrf_token_reaches_authentication_boundary() -> None:
    app = create_app(Settings(environment="test", cors_origins=["http://localhost:3000"]))

    def reject_invalid_session() -> None:
        raise AuthenticationError()

    app.dependency_overrides[get_current_principal] = reject_invalid_session
    token = "a" * 43
    with TestClient(app) as client:
        client.cookies.set("vepna_session", "opaque-session")
        client.cookies.set("vepna_csrf", token)
        result = client.post(
            "/auth/logout",
            headers={"Origin": "http://localhost:3000", "X-CSRF-Token": token},
        )
    # The fake session is invalid, but CSRF validation has allowed the request
    # through to the normal authentication dependency.
    assert result.status_code == 401


def test_user_cannot_revoke_a_guessed_or_foreign_session_id(monkeypatch) -> None:
    app = create_app(Settings(environment="test"))
    principal = SessionPrincipal(
        uuid4(), uuid4(), uuid4(), "STUDENT", datetime.now(UTC) + timedelta(hours=1)
    )
    app.dependency_overrides[get_authenticated_principal] = lambda: principal

    class MissingSession:
        async def scalar(self, _statement: object) -> None:
            return None

    @asynccontextmanager
    async def fake_db_session(*_args: object, **_kwargs: object):
        yield MissingSession()

    monkeypatch.setattr(auth_router, "db_session", fake_db_session)
    with TestClient(app) as client:
        result = client.delete(f"/auth/sessions/{uuid4()}")
    assert result.status_code == 404


def test_user_can_revoke_only_their_own_current_session(monkeypatch) -> None:
    app = create_app(Settings(environment="test"))
    principal = SessionPrincipal(
        uuid4(), uuid4(), uuid4(), "STUDENT", datetime.now(UTC) + timedelta(hours=1)
    )
    app.dependency_overrides[get_authenticated_principal] = lambda: principal
    target = AuthSession(
        id=principal.session_id,
        organization_id=principal.organization_id,
        user_id=principal.user_id,
        token_hash=b"a" * 32,
        csrf_token_hash=b"b" * 32,
        expires_at=principal.expires_at,
    )
    added: list[object] = []

    class OwnSession:
        async def scalar(self, _statement: object) -> AuthSession:
            return target

        def add(self, value: object) -> None:
            added.append(value)

    @asynccontextmanager
    async def fake_db_session(*_args: object, **_kwargs: object):
        yield OwnSession()

    monkeypatch.setattr(auth_router, "db_session", fake_db_session)
    with TestClient(app) as client:
        result = client.delete(f"/auth/sessions/{principal.session_id}")
    assert result.status_code == 204
    assert target.revoked_at is not None
    assert any(isinstance(value, AuditLog) for value in added)
