from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi import Request

from vepna import auth_deps
from vepna.auth import hash_session_token
from vepna.config import Settings
from vepna.errors import AuthenticationError, CsrfError
from vepna.models import AuthSession, Membership, User


class _Result:
    def __init__(self, row: tuple[User, Membership] | None) -> None:
        self.row = row

    def one_or_none(self) -> tuple[User, Membership] | None:
        return self.row


class _Session:
    def __init__(
        self,
        auth_session: AuthSession | None,
        row: tuple[User, Membership] | None,
    ) -> None:
        self.auth_session = auth_session
        self.row = row
        self.execute_count = 0
        self.added: list[object] = []

    async def scalar(self, _statement: object) -> AuthSession | None:
        return self.auth_session

    async def execute(self, _statement: object, _params: object = None) -> _Result:
        self.execute_count += 1
        return _Result(self.row)

    def add(self, value: object) -> None:
        self.added.append(value)


def _request(
    *,
    method: str,
    session_token: str,
    organization_id: UUID,
    csrf_token: str | None = None,
) -> Request:
    cookies = [f"vepna_session={session_token}", f"vepna_org={organization_id}"]
    headers: list[tuple[bytes, bytes]] = []
    if csrf_token is not None:
        cookies.append(f"vepna_csrf={csrf_token}")
        headers.append((b"x-csrf-token", csrf_token.encode()))
    headers.append((b"cookie", "; ".join(cookies).encode()))
    return Request(
        {
            "type": "http",
            "method": method,
            "path": "/auth/logout",
            "headers": headers,
            "query_string": b"",
            "client": ("127.0.0.1", 1234),
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )


def _identity(now: datetime, csrf_token: str) -> tuple[AuthSession, User, Membership]:
    organization_id = uuid4()
    user = User(
        id=uuid4(),
        email="student@example.com",
        password_hash="unused",
        display_name="Student",
        is_active=True,
    )
    membership = Membership(
        organization_id=organization_id,
        user_id=user.id,
        role="STUDENT",
        is_active=True,
    )
    auth_session = AuthSession(
        id=uuid4(),
        organization_id=organization_id,
        user_id=user.id,
        token_hash=hash_session_token("session-token"),
        csrf_token_hash=hash_session_token(csrf_token),
        created_at=now - timedelta(minutes=10),
        last_seen_at=now - timedelta(minutes=10),
        expires_at=now + timedelta(hours=1),
    )
    return auth_session, user, membership


@pytest.mark.asyncio
async def test_mutation_rejects_csrf_token_from_another_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    auth_session, user, membership = _identity(now, "csrf-for-this-session")
    fake_session = _Session(auth_session, (user, membership))

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    monkeypatch.setattr(auth_deps, "db_session", fake_db_session)
    monkeypatch.setattr(auth_deps, "get_settings", lambda: Settings(environment="test"))

    with pytest.raises(CsrfError):
        await auth_deps.get_current_principal(
            _request(
                method="POST",
                session_token="session-token",
                organization_id=auth_session.organization_id,
                csrf_token="valid-but-from-another-session",
            )
        )


@pytest.mark.asyncio
async def test_valid_bound_csrf_token_allows_authenticated_mutation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    csrf_token = "csrf-for-this-session"
    auth_session, user, membership = _identity(now, csrf_token)
    fake_session = _Session(auth_session, (user, membership))

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    monkeypatch.setattr(auth_deps, "db_session", fake_db_session)
    monkeypatch.setattr(auth_deps, "get_settings", lambda: Settings(environment="test"))

    principal = await auth_deps.get_current_principal(
        _request(
            method="POST",
            session_token="session-token",
            organization_id=auth_session.organization_id,
            csrf_token=csrf_token,
        )
    )
    assert principal.user_id == user.id
    assert principal.organization_id == membership.organization_id


@pytest.mark.asyncio
async def test_expired_session_is_revoked_and_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    auth_session, user, membership = _identity(now, "csrf")
    auth_session.expires_at = now - timedelta(seconds=1)
    fake_session = _Session(auth_session, (user, membership))

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    monkeypatch.setattr(auth_deps, "db_session", fake_db_session)
    monkeypatch.setattr(auth_deps, "get_settings", lambda: Settings(environment="test"))

    with pytest.raises(AuthenticationError):
        await auth_deps.get_current_principal(
            _request(
                method="GET",
                session_token="session-token",
                organization_id=auth_session.organization_id,
            )
        )
    assert auth_session.revoked_at is not None
    assert fake_session.added


@pytest.mark.asyncio
async def test_revoked_or_unknown_session_is_rejected_without_identity_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_session = _Session(None, None)

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    monkeypatch.setattr(auth_deps, "db_session", fake_db_session)
    monkeypatch.setattr(auth_deps, "get_settings", lambda: Settings(environment="test"))

    with pytest.raises(AuthenticationError):
        await auth_deps.get_current_principal(
            _request(
                method="GET",
                session_token="revoked-session-token",
                organization_id=uuid4(),
            )
        )
    assert fake_session.execute_count == 0


@pytest.mark.asyncio
async def test_missing_or_malformed_organization_selector_fails_before_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        nonlocal called
        called = True
        yield _Session(None, None)

    monkeypatch.setattr(auth_deps, "db_session", fake_db_session)
    monkeypatch.setattr(auth_deps, "get_settings", lambda: Settings(environment="test"))
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/auth/me",
            "headers": [(b"cookie", b"vepna_session=opaque; vepna_org=forged")],
            "query_string": b"",
            "client": ("127.0.0.1", 1234),
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )

    with pytest.raises(AuthenticationError):
        await auth_deps.get_current_principal(request)
    assert called is False


@pytest.mark.asyncio
async def test_platform_account_restriction_revokes_an_existing_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    auth_session, user, membership = _identity(now, "csrf")

    class RestrictedSession(_Session):
        def __init__(self) -> None:
            super().__init__(auth_session, (user, membership))
            self.scalar_calls = 0

        async def scalar(self, _statement: object) -> object:
            self.scalar_calls += 1
            return auth_session if self.scalar_calls == 1 else False

    fake_session = RestrictedSession()

    @asynccontextmanager
    async def fake_db_session(_organization_id=None):
        yield fake_session

    monkeypatch.setattr(auth_deps, "db_session", fake_db_session)
    monkeypatch.setattr(auth_deps, "get_settings", lambda: Settings(environment="test"))

    with pytest.raises(AuthenticationError):
        await auth_deps.get_current_principal(
            _request(
                method="GET",
                session_token="session-token",
                organization_id=auth_session.organization_id,
            )
        )
    assert auth_session.revoked_at is not None
    assert fake_session.added
