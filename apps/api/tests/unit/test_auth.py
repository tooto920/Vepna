from datetime import UTC, datetime, timedelta

import pytest

from vepna.auth import (
    hash_password,
    hash_session_token,
    new_session_token,
    normalize_email,
    organization_cookie_name,
    session_cookie_name,
    session_expiry,
    session_is_expired,
    verify_password,
)
from vepna.config import Settings


def test_email_normalization_is_stable() -> None:
    assert normalize_email("  Student@Example.COM ") == "student@example.com"


@pytest.mark.parametrize("email", ["", "missing-at", "a @example.com", "@example.com"])
def test_email_normalization_rejects_malformed_handles(email: str) -> None:
    with pytest.raises(ValueError):
        normalize_email(email)


def test_password_hash_verifies_only_matching_secret() -> None:
    password_hash = hash_password("correct horse battery staple")
    assert password_hash.startswith("$argon2")
    assert verify_password(password_hash, "correct horse battery staple") is True
    assert verify_password(password_hash, "wrong") is False
    assert verify_password("not-an-argon2-hash", "correct horse battery staple") is False


def test_session_token_is_opaque_and_hashes_deterministically() -> None:
    token = new_session_token()
    assert len(token) >= 40
    assert token != new_session_token()
    assert hash_session_token(token) == hash_session_token(token)
    assert len(hash_session_token(token)) == 32
    assert hash_session_token("x" * 513) == b""


def test_production_cookie_uses_host_prefix_and_expiry_is_utc() -> None:
    settings = Settings(environment="production")
    now = datetime(2026, 1, 1, tzinfo=UTC)
    assert session_cookie_name(settings) == "__Host-vepna_session"
    assert organization_cookie_name(settings) == "__Host-vepna_org"
    assert session_expiry(settings, now=now) == now + timedelta(hours=12)


def test_session_requires_both_absolute_and_idle_expiry() -> None:
    settings = Settings(session_idle_timeout_minutes=30)
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert not session_is_expired(
        settings,
        expires_at=now + timedelta(hours=1),
        last_seen_at=now - timedelta(minutes=29),
        now=now,
    )
    assert session_is_expired(
        settings,
        expires_at=now + timedelta(hours=1),
        last_seen_at=now - timedelta(minutes=30),
        now=now,
    )
    assert session_is_expired(
        settings,
        expires_at=now - timedelta(seconds=1),
        last_seen_at=now,
        now=now,
    )
