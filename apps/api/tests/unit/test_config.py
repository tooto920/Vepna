"""Settings behavior: defaults, env override, validation."""

import pytest
from pydantic import SecretStr

from vepna.config import Settings, validate_database_url, validate_runtime_settings


def test_defaults_are_safe_for_development() -> None:
    s = Settings()  # conftest clears all VEPNA_* env vars
    assert not s.ai_enabled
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


def test_production_rejects_development_security_defaults() -> None:
    with pytest.raises(ValueError, match="database credentials"):
        validate_runtime_settings(Settings(environment="production"))


def test_production_accepts_explicit_secure_runtime_configuration() -> None:
    settings = Settings(
        environment="production",
        database_url=(
            "postgresql+psycopg://vepna_app:strong-test-password@db.example.test:5432/vepna"
        ),
        cors_origins=["https://app.example.test"],
        ai_provider="ollama",
        ai_enabled=False,
        email_provider="smtp",
        email_public_origin="https://app.example.test",
        email_smtp_host="smtp.example.test",
        email_smtp_starttls=True,
        mfa_encryption_key="MsEfA6jMvX1bTScImVHr6OoZsIu9tJsKu914pjruTOg=",
        platform_webauthn_rp_id="example.test",
        platform_webauthn_origins=["https://app.example.test"],
    )
    validate_runtime_settings(settings)


def test_session_touch_interval_must_fit_inside_idle_window() -> None:
    with pytest.raises(ValueError, match="touch interval"):
        Settings(session_idle_timeout_minutes=5, session_touch_interval_seconds=300)


def test_production_rejects_short_metrics_tokens_and_remote_plaintext_ai() -> None:
    base = {
        "environment": "production",
        "database_url": (
            "postgresql+psycopg://vepna_app:strong-test-password@db.example.test:5432/vepna"
        ),
        "cors_origins": ["https://app.example.test"],
        "ai_provider": "ollama",
        "email_provider": "smtp",
        "email_public_origin": "https://app.example.test",
        "email_smtp_host": "smtp.example.test",
        "email_smtp_starttls": True,
        "mfa_encryption_key": "MsEfA6jMvX1bTScImVHr6OoZsIu9tJsKu914pjruTOg=",
        "platform_webauthn_rp_id": "example.test",
        "platform_webauthn_origins": ["https://app.example.test"],
    }
    with pytest.raises(ValueError, match="metrics token"):
        validate_runtime_settings(Settings(**base, metrics_token="too-short"))
    with pytest.raises(ValueError, match="not allowed"):
        validate_runtime_settings(
            Settings(**base, ai_enabled=True, ai_base_url="http://169.254.169.254/latest/meta-data")
        )


def test_production_private_ollama_http_requires_explicit_acknowledgement() -> None:
    base = {
        "environment": "production",
        "database_url": (
            "postgresql+psycopg://vepna_app:strong-test-password@db.example.test:5432/vepna"
        ),
        "cors_origins": ["https://app.example.test"],
        "ai_enabled": True,
        "ai_provider": "ollama",
        "ai_base_url": "http://10.20.0.15:11434",
        "email_provider": "smtp",
        "email_public_origin": "https://app.example.test",
        "email_smtp_host": "smtp.example.test",
        "email_smtp_starttls": True,
        "mfa_encryption_key": "MsEfA6jMvX1bTScImVHr6OoZsIu9tJsKu914pjruTOg=",
        "platform_webauthn_rp_id": "example.test",
        "platform_webauthn_origins": ["https://app.example.test"],
    }
    with pytest.raises(ValueError, match="ALLOW_INSECURE_PRIVATE_NETWORK"):
        validate_runtime_settings(Settings(**base))
    validate_runtime_settings(Settings(**base, ai_allow_insecure_private_network=True))


def test_production_rejects_platform_development_access_and_unsafe_webauthn() -> None:
    base = {
        "environment": "production",
        "database_url": "postgresql+psycopg://vepna_app:strong-password@db.test:5432/vepna",
        "cors_origins": ["https://app.example.test"],
        "email_provider": "smtp",
        "email_public_origin": "https://app.example.test",
        "email_smtp_host": "smtp.example.test",
        "email_smtp_starttls": True,
        "mfa_encryption_key": "MsEfA6jMvX1bTScImVHr6OoZsIu9tJsKu914pjruTOg=",
    }
    with pytest.raises(ValueError, match="development access"):
        validate_runtime_settings(
            Settings(
                **base,
                platform_dev_access=True,
                platform_webauthn_rp_id="example.test",
                platform_webauthn_origins=["https://app.example.test"],
            )
        )
    with pytest.raises(ValueError, match="localhost"):
        validate_runtime_settings(Settings(**base))
    with pytest.raises(ValueError, match="HTTPS"):
        validate_runtime_settings(
            Settings(
                **base,
                platform_webauthn_rp_id="example.test",
                platform_webauthn_origins=["http://app.example.test"],
            )
        )
