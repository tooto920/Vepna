"""Password hashing and opaque server-side session primitives."""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from vepna.config import Settings
from vepna.errors import AuthenticationError

_EMAIL_RE = re.compile(r"^[^@\s]{1,128}@[^@\s]{1,255}$")
_SESSION_TOKEN_BYTES = 32
_password_hasher = PasswordHasher()


@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    """A normal identity session; tenant context is optional for platform-only users."""

    session_id: UUID
    user_id: UUID
    organization_id: UUID | None
    role: str | None
    expires_at: datetime
    platform_operator: bool = False


@dataclass(frozen=True, slots=True)
class SessionPrincipal:
    """A tenant-bound identity safe to inject into ordinary school APIs."""

    session_id: UUID
    user_id: UUID
    organization_id: UUID
    role: str
    expires_at: datetime
    platform_operator: bool = False


def normalize_email(value: str) -> str:
    """Normalize the login handle consistently before every lookup/write."""
    # The database invariant is lower(email); use the same normalization here
    # rather than Unicode casefold, which can produce a different string.
    normalized = value.strip().lower()
    if len(normalized) > 320 or not _EMAIL_RE.fullmatch(normalized):
        raise ValueError("email must be a valid address")
    return normalized


def hash_password(password: str) -> str:
    if not password or len(password) > 1024:
        raise ValueError("password length is outside the supported range")
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify an Argon2 hash while treating malformed hashes as a mismatch."""
    if not password or len(password) > 1024:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(_SESSION_TOKEN_BYTES)


def new_csrf_token() -> str:
    """Return an unpredictable double-submit token for browser mutations."""
    return secrets.token_urlsafe(_SESSION_TOKEN_BYTES)


def hash_session_token(token: str) -> bytes:
    if not token or len(token) > 512:
        return b""
    return hashlib.sha256(token.encode("utf-8")).digest()


def session_cookie_name(settings: Settings) -> str:
    return "__Host-vepna_session" if settings.is_production else "vepna_session"


def csrf_cookie_name(settings: Settings) -> str:
    return "__Host-vepna_csrf" if settings.is_production else "vepna_csrf"


def organization_cookie_name(settings: Settings) -> str:
    """Return the tenant-selector cookie used before the session RLS lookup.

    The selector is not trusted as identity: authentication still requires a
    matching opaque session token in the selected organization. A forged
    selector can therefore only make authentication fail closed.
    """
    return "__Host-vepna_org" if settings.is_production else "vepna_org"


def platform_user_cookie_name(settings: Settings) -> str:
    """Untrusted selector for resolving membership-free platform sessions."""
    return "__Host-vepna_platform_user" if settings.is_production else "vepna_platform_user"


def session_expiry(settings: Settings, *, now: datetime | None = None) -> datetime:
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return current + timedelta(hours=settings.session_ttl_hours)


def session_is_expired(
    settings: Settings,
    *,
    expires_at: datetime,
    last_seen_at: datetime,
    now: datetime | None = None,
) -> bool:
    """Apply both absolute and idle session limits using timezone-aware UTC."""
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return current >= expires_at or current >= last_seen_at + timedelta(
        minutes=settings.session_idle_timeout_minutes
    )


def reject_authentication() -> AuthenticationError:
    """Single generic error used for all login failure branches."""
    return AuthenticationError()
