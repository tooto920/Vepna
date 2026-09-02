"""Standard TOTP and recovery-code primitives for platform operators."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime

import pyotp
from cryptography.fernet import Fernet, InvalidToken

from vepna.config import get_settings
from vepna.errors import ServiceUnavailableError

_TOTP_INTERVAL = 30
_RECOVERY_CODE_COUNT = 10


def _fernet() -> Fernet:
    key = get_settings().mfa_encryption_key
    if key is None:
        raise ServiceUnavailableError("Platformové MFA není nakonfigurováno.")
    return Fernet(key.get_secret_value().encode("ascii"))


def generate_totp_secret() -> str:
    return pyotp.random_base32(length=32)


def encrypt_totp_secret(secret: str) -> bytes:
    return _fernet().encrypt(secret.encode("ascii"))


def decrypt_totp_secret(ciphertext: bytes) -> str:
    try:
        return _fernet().decrypt(ciphertext).decode("ascii")
    except (InvalidToken, UnicodeDecodeError) as exc:
        raise ServiceUnavailableError("Platformové MFA nelze bezpečně ověřit.") from exc


def provisioning_uri(*, secret: str, account_name: str) -> str:
    return pyotp.TOTP(secret, interval=_TOTP_INTERVAL).provisioning_uri(
        name=account_name,
        issuer_name="Vepna Platform",
    )


def verify_totp(
    *,
    secret: str,
    code: str,
    last_used_step: int | None,
    now: datetime | None = None,
) -> int | None:
    """Accept ±1 time step and return the exact step for replay prevention."""
    normalized = code.strip().replace(" ", "")
    if len(normalized) != 6 or not normalized.isascii() or not normalized.isdigit():
        return None
    current = now or datetime.now(UTC)
    step = int(current.timestamp()) // _TOTP_INTERVAL
    totp = pyotp.TOTP(secret, interval=_TOTP_INTERVAL)
    for offset in (0, -1, 1):
        candidate_step = step + offset
        if last_used_step is not None and candidate_step <= last_used_step:
            continue
        expected = totp.at(candidate_step * _TOTP_INTERVAL)
        if secrets.compare_digest(expected, normalized):
            return candidate_step
    return None


def generate_recovery_codes() -> list[str]:
    codes: list[str] = []
    for _ in range(_RECOVERY_CODE_COUNT):
        raw = secrets.token_hex(6).upper()
        codes.append(f"{raw[:4]}-{raw[4:8]}-{raw[8:]}")
    return codes


def normalize_recovery_code(code: str) -> str:
    return code.strip().replace("-", "").replace(" ", "").upper()


def recovery_code_hash(code: str) -> bytes:
    return hashlib.sha256(normalize_recovery_code(code).encode("ascii", "ignore")).digest()
