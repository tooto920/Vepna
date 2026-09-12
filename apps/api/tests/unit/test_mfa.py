from datetime import UTC, datetime, timedelta

import pyotp
from cryptography.fernet import Fernet

from vepna.config import get_settings
from vepna.mfa import (
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    generate_totp_secret,
    recovery_code_hash,
    verify_totp,
)


def test_totp_secret_is_encrypted_and_round_trips(monkeypatch) -> None:
    monkeypatch.setenv("VEPNA_MFA_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    secret = generate_totp_secret()
    ciphertext = encrypt_totp_secret(secret)
    assert secret.encode() not in ciphertext
    assert decrypt_totp_secret(ciphertext) == secret


def test_totp_verification_has_bounded_drift_and_replay_resistance() -> None:
    secret = generate_totp_secret()
    now = datetime(2026, 8, 30, 12, 0, tzinfo=UTC)
    code = pyotp.TOTP(secret).at(now)
    step = verify_totp(secret=secret, code=code, last_used_step=None, now=now)
    assert step is not None
    assert verify_totp(secret=secret, code=code, last_used_step=step, now=now) is None
    too_old = pyotp.TOTP(secret).at(now - timedelta(seconds=60))
    assert verify_totp(secret=secret, code=too_old, last_used_step=None, now=now) is None
    assert verify_totp(secret=secret, code="00000000", last_used_step=None, now=now) is None


def test_recovery_codes_are_unique_and_only_hashes_need_persisting() -> None:
    codes = generate_recovery_codes()
    assert len(codes) == 10
    assert len(set(codes)) == 10
    hashes = {recovery_code_hash(code) for code in codes}
    assert len(hashes) == 10
    assert all(code.encode() not in digest for code, digest in zip(codes, hashes, strict=True))
