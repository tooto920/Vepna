"""Settings behavior: defaults, env override, validation."""

import pytest
from pydantic import SecretStr

from vepna.config import Settings, validate_database_url


def test_defaults_are_safe_for_development() -> None:
    s = Settings()  # conftest clears all VEPNA_* env vars
    assert s.ai_provider == "fake"
    assert s.openrouter_api_key is None
    assert not s.is_production
    assert s.ai_max_attempts >= 1  # bounded retries by construction


def test_openrouter_key_loaded_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VEPNA_OPENROUTER_API_KEY", "sk-or-test-value")
    s = Settings()
    assert isinstance(s.openrouter_api_key, SecretStr)
    # SecretStr prevents accidental exposure via repr/logs.
    assert "sk-or-test-value" not in repr(s)
    assert str(s.openrouter_api_key) != "sk-or-test-value"


def test_validate_database_url_rejects_wrong_scheme() -> None:
    with pytest.raises(ValueError, match="postgresql\\+psycopg"):
        validate_database_url("postgresql://u:p@localhost/db")


def test_validate_database_url_accepts_valid() -> None:
    validate_database_url("postgresql+psycopg://vepna_app:x@localhost:5432/vepna")


def test_database_url_errors_do_not_echo_credentials() -> None:
    secret_url = "postgresql+psycopg://vepna_app:super-secret@"
    with pytest.raises(ValueError, match="malformed") as excinfo:
        validate_database_url(secret_url)
    assert "super-secret" not in str(excinfo.value)


def test_settings_reject_unbounded_ai_configuration() -> None:
    with pytest.raises(ValueError):
        Settings(ai_max_attempts=0)
    with pytest.raises(ValueError):
        Settings(ai_request_timeout_s=0)
    with pytest.raises(ValueError):
        Settings(cors_origins=["*"])


def test_cors_origins_are_normalized_to_origins() -> None:
    settings = Settings(cors_origins=["http://localhost:3000/"])
    assert settings.cors_origins == ["http://localhost:3000"]
