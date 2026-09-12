"""Platform-control authorization, validation and state semantics."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import Request
from pydantic import ValidationError

from vepna.auth import SessionPrincipal
from vepna.errors import ConflictError, ForbiddenError
from vepna.models import (
    AuditLog,
    AuthSession,
    PlatformAuditEvent,
    PlatformCredential,
    PlatformUserControl,
    User,
)
from vepna.platform_auth import (
    PlatformPrincipal,
    get_platform_principal,
    get_platform_vault_principal,
)
from vepna.routers.platform import (
    ApplyActionsRequest,
    PendingActionRequest,
    _apply_action,
    _effective_state,
)


class _ScalarSession:
    def __init__(self, value: object) -> None:
        self.value = value
        self.added: list[object] = []

    async def scalar(self, _statement: object) -> object:
        return self.value

    def add(self, value: object) -> None:
        self.added.append(value)


class _Result:
    rowcount = 2


class _VaultResult:
    def __init__(self, row: object) -> None:
        self.row = row

    def one_or_none(self) -> object:
        return self.row


class _VaultSession:
    def __init__(self, row: object) -> None:
        self.row = row

    async def execute(self, _statement: object) -> _VaultResult:
        return _VaultResult(self.row)


class _ActionSession:
    def __init__(self, user: User, control: PlatformUserControl | None = None) -> None:
        self.values = [user, control]
        self.added: list[object] = []

    async def scalar(self, _statement: object) -> object:
        return self.values.pop(0)

    async def execute(self, _statement: object) -> _Result:
        return _Result()

    def add(self, value: object) -> None:
        self.added.append(value)


def _session_principal() -> SessionPrincipal:
    return SessionPrincipal(
        session_id=uuid4(),
        user_id=uuid4(),
        organization_id=uuid4(),
        role="SCHOOL_ADMIN",
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


@pytest.mark.asyncio
async def test_school_membership_never_implies_platform_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[_ScalarSession] = []

    @asynccontextmanager
    async def fake_db_session(*_args: object, **_kwargs: object):
        session = _ScalarSession(False)
        sessions.append(session)
        yield session

    monkeypatch.setattr("vepna.platform_auth.db_session", fake_db_session)
    request = Request({"type": "http", "method": "GET", "path": "/platform/access", "headers": []})
    with pytest.raises(ForbiddenError):
        await get_platform_principal(request, _session_principal())
    assert len(sessions) == 2
    assert isinstance(sessions[1].added[0], AuditLog)
    assert sessions[1].added[0].action == "platform.access_denied"


@pytest.mark.asyncio
async def test_dedicated_operator_grant_is_required_and_sufficient(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @asynccontextmanager
    async def fake_db_session(*_args: object, **_kwargs: object):
        yield _ScalarSession(True)

    monkeypatch.setattr("vepna.platform_auth.db_session", fake_db_session)
    principal = _session_principal()
    request = Request({"type": "http", "method": "GET", "path": "/platform/access", "headers": []})
    result = await get_platform_principal(request, principal)
    assert result.user_id == principal.user_id


def test_bulk_validation_rejects_duplicates_oversize_and_missing_reason() -> None:
    user_id = uuid4()
    with pytest.raises(ValidationError):
        ApplyActionsRequest(
            actions=[
                PendingActionRequest(action="REVOKE_SESSIONS", target_user_id=user_id),
                PendingActionRequest(action="REVOKE_SESSIONS", target_user_id=user_id),
            ]
        )
    with pytest.raises(ValidationError):
        ApplyActionsRequest(
            actions=[
                PendingActionRequest(action="REVOKE_SESSIONS", target_user_id=uuid4())
                for _ in range(26)
            ]
        )
    with pytest.raises(ValidationError):
        PendingActionRequest(action="BLOCK_USER", target_user_id=user_id)
    with pytest.raises(ValidationError):
        ApplyActionsRequest(
            actions=[
                PendingActionRequest(
                    action="SUSPEND_USER", target_user_id=user_id, reason="review"
                ),
                PendingActionRequest(action="REACTIVATE_USER", target_user_id=user_id),
            ]
        )


def test_membership_and_suspension_inputs_are_strictly_bound() -> None:
    with pytest.raises(ValidationError):
        PendingActionRequest(action="TERMINATE_MEMBERSHIP", target_user_id=uuid4(), reason="risk")
    with pytest.raises(ValidationError):
        PendingActionRequest(
            action="REVOKE_SESSIONS",
            target_user_id=uuid4(),
            organization_id=uuid4(),
        )
    with pytest.raises(ValidationError):
        PendingActionRequest(
            action="SUSPEND_USER",
            target_user_id=uuid4(),
            reason="risk",
            suspended_until=datetime.now(UTC) + timedelta(days=366),
        )
    with pytest.raises(ValidationError):
        PendingActionRequest(
            action="REQUEST_DELETION",
            target_user_id=uuid4(),
            reason="privacy request",
        )
    deletion = PendingActionRequest(
        action="REQUEST_DELETION",
        target_user_id=uuid4(),
        reason="privacy request",
        confirmation=" USER@EXAMPLE.TEST ",
    )
    assert deletion.confirmation == "user@example.test"
    with pytest.raises(ValidationError):
        ApplyActionsRequest(
            actions=[
                deletion,
                PendingActionRequest(action="REVOKE_SESSIONS", target_user_id=uuid4()),
            ]
        )


def test_expired_temporary_suspension_becomes_effectively_active() -> None:
    now = datetime.now(UTC)
    control = PlatformUserControl(
        user_id=uuid4(),
        state="SUSPENDED",
        reason="Temporary investigation",
        suspended_until=now - timedelta(seconds=1),
        updated_by_user_id=uuid4(),
    )
    assert _effective_state(control, now) == "ACTIVE"


@pytest.mark.asyncio
async def test_suspension_revokes_sessions_and_emits_redacted_audit() -> None:
    actor = uuid4()
    target = User(
        id=uuid4(),
        email="target@example.test",
        display_name="Target User",
        password_hash="not-exposed",
    )
    session = _ActionSession(target)
    revoked = await _apply_action(
        session,  # type: ignore[arg-type]
        actor_user_id=actor,
        item=PendingActionRequest(
            action="SUSPEND_USER",
            target_user_id=target.id,
            reason="Security review",
        ),
        now=datetime.now(UTC),
    )
    assert revoked == 2
    control = next(item for item in session.added if isinstance(item, PlatformUserControl))
    audit = next(item for item in session.added if isinstance(item, PlatformAuditEvent))
    assert control.state == "SUSPENDED"
    assert audit.action == "platform.action.suspend_user"
    assert "password" not in audit.event_metadata


@pytest.mark.asyncio
async def test_operator_cannot_restrict_own_account_in_batch() -> None:
    actor = uuid4()
    user = User(
        id=actor,
        email="operator@example.test",
        display_name="Operator",
        password_hash="not-exposed",
    )
    session = _ActionSession(user)
    with pytest.raises(ConflictError):
        await _apply_action(
            session,  # type: ignore[arg-type]
            actor_user_id=actor,
            item=PendingActionRequest(
                action="DEACTIVATE_USER",
                target_user_id=actor,
                reason="Accidental self action",
            ),
            now=datetime.now(UTC),
        )


def test_platform_principal_carries_no_client_supplied_role() -> None:
    principal = PlatformPrincipal(session=_session_principal())
    assert not hasattr(principal, "role")


@pytest.mark.asyncio
async def test_platform_vault_requires_live_elevation_and_non_revoked_credential(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    identity = _session_principal()
    platform = PlatformPrincipal(session=identity)
    credential = PlatformCredential(
        id=uuid4(),
        user_id=identity.user_id,
        credential_id=b"credential",
        public_key=b"public-key",
        sign_count=0,
        transports=[],
        device_type="single_device",
        backed_up=False,
        name="Test device",
    )
    auth_session = AuthSession(
        id=identity.session_id,
        organization_id=identity.organization_id,
        user_id=identity.user_id,
        token_hash=b"t" * 32,
        csrf_token_hash=b"c" * 32,
        expires_at=identity.expires_at,
        platform_credential_id=credential.id,
        platform_elevated_until=datetime.now(UTC) - timedelta(seconds=1),
    )

    @asynccontextmanager
    async def fake_db_session(*_args: object, **_kwargs: object):
        yield _VaultSession((auth_session, credential))

    monkeypatch.setattr("vepna.platform_auth.db_session", fake_db_session)
    request = Request({"type": "http", "method": "GET", "path": "/platform/users", "headers": []})
    with pytest.raises(ForbiddenError):
        await get_platform_vault_principal(request, platform)

    auth_session.platform_elevated_until = datetime.now(UTC) + timedelta(minutes=5)
    credential.revoked_at = datetime.now(UTC)
    with pytest.raises(ForbiddenError):
        await get_platform_vault_principal(request, platform)

    credential.revoked_at = None
    vault = await get_platform_vault_principal(request, platform)
    assert vault.credential_id == credential.id
    assert not vault.development_bypass
