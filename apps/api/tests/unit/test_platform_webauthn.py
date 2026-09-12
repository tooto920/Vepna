"""Security invariants around Operations HQ WebAuthn challenges."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
from fastapi import Request, Response
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn.helpers.exceptions import InvalidAuthenticationResponse

from vepna.auth import SessionPrincipal
from vepna.config import Settings
from vepna.errors import AuthenticationError
from vepna.models import AuthSession, PlatformCredential, PlatformWebauthnChallenge
from vepna.platform_auth import PlatformPrincipal
from vepna.routers.platform_webauthn import (
    AuthenticationVerifyRequest,
    RegistrationVerifyRequest,
    _consume_challenge,
    _safe_transports,
    verify_authentication,
)


def _principal() -> PlatformPrincipal:
    return PlatformPrincipal(
        session=SessionPrincipal(
            session_id=uuid4(),
            user_id=uuid4(),
            organization_id=uuid4(),
            role="SCHOOL_ADMIN",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            platform_operator=True,
        )
    )


def _challenge(principal: PlatformPrincipal, *, expired: bool = False) -> PlatformWebauthnChallenge:
    return PlatformWebauthnChallenge(
        user_id=principal.user_id,
        session_id=principal.session_id,
        purpose="AUTHENTICATION",
        challenge=b"c" * 32,
        expires_at=datetime.now(UTC) + (timedelta(seconds=-1) if expired else timedelta(minutes=5)),
    )


class _ChallengeSession:
    def __init__(self, challenge: PlatformWebauthnChallenge) -> None:
        self.challenge = challenge

    async def scalar(self, _statement: object) -> PlatformWebauthnChallenge | None:
        return self.challenge if self.challenge.used_at is None else None


class _VerificationSession:
    def __init__(
        self,
        challenge: PlatformWebauthnChallenge,
        auth_session: AuthSession,
        credential: PlatformCredential | None,
        *,
        factor_enabled: bool = True,
    ) -> None:
        self.values: list[object | None] = [
            challenge if challenge.used_at is None else None,
            auth_session,
            auth_session.user_id if factor_enabled else None,
            credential,
        ]
        self.added: list[object] = []

    async def scalar(self, _statement: object) -> object | None:
        return self.values.pop(0)

    def add(self, value: object) -> None:
        self.added.append(value)


def _fake_db_context(fake_session: _VerificationSession) -> Any:
    @asynccontextmanager
    async def context(*_args: object, **_kwargs: object) -> AsyncIterator[_VerificationSession]:
        yield fake_session

    return context


def test_webauthn_payloads_are_structured_and_bounded() -> None:
    with pytest.raises(ValidationError):
        AuthenticationVerifyRequest(credential={"response": {}})
    with pytest.raises(ValidationError):
        RegistrationVerifyRequest(
            name="Browser",
            credential={"id": "credential", "response": {"blob": "x" * (129 * 1024)}},
        )


def test_transports_are_allowlisted_deduplicated_and_bounded() -> None:
    credential = {
        "response": {"transports": ["internal", "usb", "internal", "invented", 42, "hybrid"]}
    }
    assert _safe_transports(credential) == ["internal", "usb", "hybrid"]


@pytest.mark.asyncio
async def test_challenge_is_expiring_and_single_use() -> None:
    principal = _principal()
    valid = _challenge(principal)
    session = _ChallengeSession(valid)
    assert (
        await _consume_challenge(
            cast(AsyncSession, session), principal=principal, purpose="AUTHENTICATION"
        )
        is valid
    )
    assert valid.used_at is not None
    assert (
        await _consume_challenge(
            cast(AsyncSession, session), principal=principal, purpose="AUTHENTICATION"
        )
        is None
    )

    expired = _challenge(principal, expired=True)
    assert (
        await _consume_challenge(
            cast(AsyncSession, _ChallengeSession(expired)),
            principal=principal,
            purpose="AUTHENTICATION",
        )
        is None
    )
    assert expired.used_at is not None


@pytest.mark.asyncio
async def test_authentication_uses_server_challenge_rp_origin_and_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal()
    challenge = _challenge(principal)
    auth_session = AuthSession(
        id=principal.session_id,
        organization_id=principal.session.organization_id,
        user_id=principal.user_id,
        token_hash=b"t" * 32,
        csrf_token_hash=b"c" * 32,
        expires_at=principal.session.expires_at,
        platform_primary_verified_until=datetime.now(UTC) + timedelta(minutes=5),
    )
    credential = PlatformCredential(
        id=uuid4(),
        user_id=principal.user_id,
        credential_id=b"credential",
        public_key=b"public-key",
        sign_count=4,
        transports=["internal"],
        device_type="single_device",
        backed_up=False,
        name="Test browser",
        created_at=datetime.now(UTC),
    )
    fake_session = _VerificationSession(challenge, auth_session, credential)

    async def no_rate_limit(*_args: object, **_kwargs: object) -> None:
        return None

    verified_arguments: dict[str, object] = {}

    def fake_verify(**kwargs: object) -> SimpleNamespace:
        verified_arguments.update(kwargs)
        return SimpleNamespace(new_sign_count=5)

    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.db_session", _fake_db_context(fake_session)
    )
    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.enforce_sensitive_action_rate_limit", no_rate_limit
    )
    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.verify_authentication_response", fake_verify
    )
    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.get_settings",
        lambda: Settings(
            environment="test",
            platform_webauthn_rp_id="localhost",
            platform_webauthn_origins=["http://localhost:3000"],
        ),
    )

    result = await verify_authentication(
        AuthenticationVerifyRequest(
            credential={"id": "Y3JlZGVudGlhbA", "response": {"signature": "ignored"}}
        ),
        Request({"type": "http", "method": "POST", "path": "/platform", "headers": []}),
        principal,
        Response(),
    )

    assert result.id == credential.id
    assert verified_arguments["expected_challenge"] == b"c" * 32
    assert verified_arguments["expected_rp_id"] == "localhost"
    assert verified_arguments["expected_origin"] == ["http://localhost:3000"]
    assert verified_arguments["require_user_verification"] is True
    assert verified_arguments["credential_current_sign_count"] == 4
    assert credential.sign_count == 5
    assert challenge.used_at is not None
    assert auth_session.platform_credential_id == credential.id
    assert auth_session.platform_elevated_until is not None


@pytest.mark.asyncio
async def test_invalid_origin_rp_signature_or_revoked_credential_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal()
    auth_session = AuthSession(
        id=principal.session_id,
        organization_id=principal.session.organization_id,
        user_id=principal.user_id,
        token_hash=b"t" * 32,
        csrf_token_hash=b"c" * 32,
        expires_at=principal.session.expires_at,
        platform_primary_verified_until=datetime.now(UTC) + timedelta(minutes=5),
    )

    async def no_rate_limit(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.enforce_sensitive_action_rate_limit", no_rate_limit
    )
    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.get_settings", lambda: Settings(environment="test")
    )

    for credential, verifier_fails in (
        (None, False),
        (
            PlatformCredential(
                id=uuid4(),
                user_id=principal.user_id,
                credential_id=b"credential",
                public_key=b"public-key",
                sign_count=0,
                transports=[],
                device_type="single_device",
                backed_up=False,
                name="Revoked or invalid test credential",
                created_at=datetime.now(UTC),
            ),
            True,
        ),
    ):
        challenge = _challenge(principal)
        fake_session = _VerificationSession(challenge, auth_session, credential)
        monkeypatch.setattr(
            "vepna.routers.platform_webauthn.db_session", _fake_db_context(fake_session)
        )
        if verifier_fails:
            monkeypatch.setattr(
                "vepna.routers.platform_webauthn.verify_authentication_response",
                lambda **_kwargs: (_ for _ in ()).throw(
                    InvalidAuthenticationResponse("origin, RP, challenge or signature mismatch")
                ),
            )
        with pytest.raises(AuthenticationError):
            await verify_authentication(
                AuthenticationVerifyRequest(
                    credential={"id": "Y3JlZGVudGlhbA", "response": {"signature": "invalid"}}
                ),
                Request({"type": "http", "method": "POST", "path": "/platform", "headers": []}),
                principal,
                Response(),
            )
        assert challenge.used_at is not None
        assert auth_session.platform_elevated_until is None


@pytest.mark.asyncio
async def test_authentication_rechecks_enabled_mfa_before_unlocking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    principal = _principal()
    challenge = _challenge(principal)
    auth_session = AuthSession(
        id=principal.session_id,
        organization_id=principal.session.organization_id,
        user_id=principal.user_id,
        token_hash=b"t" * 32,
        csrf_token_hash=b"c" * 32,
        expires_at=principal.session.expires_at,
        platform_primary_verified_until=datetime.now(UTC) + timedelta(minutes=5),
    )
    credential = PlatformCredential(
        id=uuid4(),
        user_id=principal.user_id,
        credential_id=b"credential",
        public_key=b"public-key",
        sign_count=0,
        transports=[],
        device_type="single_device",
        backed_up=False,
        name="Test credential",
        created_at=datetime.now(UTC),
    )
    fake_session = _VerificationSession(
        challenge,
        auth_session,
        credential,
        factor_enabled=False,
    )

    async def no_rate_limit(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.db_session", _fake_db_context(fake_session)
    )
    monkeypatch.setattr(
        "vepna.routers.platform_webauthn.enforce_sensitive_action_rate_limit", no_rate_limit
    )

    with pytest.raises(AuthenticationError):
        await verify_authentication(
            AuthenticationVerifyRequest(
                credential={"id": "Y3JlZGVudGlhbA", "response": {"signature": "ignored"}}
            ),
            Request({"type": "http", "method": "POST", "path": "/platform", "headers": []}),
            principal,
            Response(),
        )

    assert challenge.used_at is not None
    assert auth_session.platform_elevated_until is None
