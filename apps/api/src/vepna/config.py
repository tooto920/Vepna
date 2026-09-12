"""Application configuration.

All configuration comes from environment variables (12-factor). No secrets are
ever hard-coded. See .env.example for the full reference.
"""

from functools import lru_cache
from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, PostgresDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Process-wide settings, loaded once from the environment."""

    model_config = SettingsConfigDict(
        env_prefix="VEPNA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # --- Application ---------------------------------------------------------
    environment: Literal["dev", "test", "staging", "production"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # --- Database ------------------------------------------------------------
    database_url: str = "postgresql+psycopg://vepna_app:vepna_app@localhost:5432/vepna"

    # --- Authentication ------------------------------------------------------
    session_ttl_hours: int = Field(default=12, ge=1, le=168)
    session_idle_timeout_minutes: int = Field(default=720, ge=5, le=1440)
    session_touch_interval_seconds: int = Field(default=300, ge=30, le=3600)
    login_ip_limit_per_hour: int = Field(default=20, ge=1, le=1000)
    login_account_limit_per_hour: int = Field(default=10, ge=1, le=1000)
    sensitive_action_ip_limit_per_hour: int = Field(default=30, ge=1, le=1000)
    sensitive_action_account_limit_per_hour: int = Field(default=10, ge=1, le=1000)
    member_activation_ttl_hours: int = Field(default=48, ge=1, le=168)
    password_reset_ttl_minutes: int = Field(default=30, ge=10, le=120)
    platform_elevation_minutes: int = Field(default=10, ge=5, le=30)
    platform_primary_verification_minutes: int = Field(default=10, ge=5, le=30)
    platform_webauthn_challenge_ttl_minutes: int = Field(default=5, ge=1, le=10)
    platform_webauthn_rp_id: str = Field(default="localhost", min_length=1, max_length=253)
    platform_webauthn_rp_name: str = Field(
        default="Vepna Operations HQ", min_length=1, max_length=100
    )
    platform_webauthn_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    platform_dev_access: bool = False
    mfa_pending_ttl_minutes: int = Field(default=15, ge=5, le=60)
    mfa_encryption_key: SecretStr | None = None

    # --- Transactional email ------------------------------------------------
    email_provider: Literal["memory", "smtp", "disabled"] = "memory"
    email_public_origin: str = "http://localhost:3000"
    email_from_address: str = "no-reply@vepna.local"
    email_from_name: str = Field(default="Vepna", min_length=1, max_length=100)
    email_smtp_host: str | None = None
    email_smtp_port: int = Field(default=1025, ge=1, le=65535)
    email_smtp_username: str | None = None
    email_smtp_password: SecretStr | None = None
    email_smtp_starttls: bool = False
    email_smtp_timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    email_dev_token_preview: bool = False

    # --- Redis ---------------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    metrics_token: SecretStr | None = None

    # --- AI / inference (provider-agnostic; see vepna/ai/factory.py) ----------
    # fake | openrouter | ollama — never hard-code a provider in business logic.
    ai_enabled: bool = False
    ai_provider: str = "fake"
    ai_model: str = Field(default="qwen2.5-coder:7b", min_length=1, max_length=200)
    ai_base_url: str | None = None  # overrides the provider default base URL
    ai_request_timeout_s: float = Field(default=60.0, gt=0, le=300)
    ai_max_response_tokens: int = Field(default=700, ge=64, le=4096)
    ai_max_response_chars: int = Field(default=12_000, ge=512, le=64_000)
    ai_max_attempts: int = Field(default=3, ge=1, le=10)  # total attempts per request
    ai_backoff_base_s: float = Field(default=0.5, ge=0, le=60)
    ai_backoff_max_s: float = Field(default=8.0, ge=0, le=300)
    ai_breaker_failure_threshold: int = Field(default=5, ge=1, le=100)
    ai_breaker_open_s: float = Field(default=30.0, ge=0, le=3600)
    ai_user_limit_per_hour: int = Field(default=30, ge=1, le=10_000)
    ai_org_limit_per_day: int = Field(default=500, ge=1, le=1_000_000)
    ai_org_concurrent_limit: int = Field(default=5, ge=1, le=100)
    # An explicit operator acknowledgement is required before production uses
    # unencrypted HTTP to a different private-network host.
    ai_allow_insecure_private_network: bool = False
    openrouter_api_key: SecretStr | None = None  # env only — never logged

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        if not origins:
            return []
        if "*" in origins:
            raise ValueError("cors_origins must not contain '*' when credentials are enabled")
        normalized: list[str] = []
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError("cors_origins entries must be absolute origins without paths")
            normalized.append(f"{parsed.scheme}://{parsed.netloc}")
        return normalized

    @field_validator("ai_provider")
    @classmethod
    def validate_ai_provider(cls, value: str) -> str:
        if value not in {"fake", "openrouter", "ollama"}:
            raise ValueError("VEPNA_AI_PROVIDER must be one of fake, openrouter, ollama")
        return value

    @field_validator("ai_base_url")
    @classmethod
    def validate_ai_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
            or any(ch.isspace() for ch in value)
        ):
            raise ValueError("ai_base_url must be an absolute HTTP(S) URL")
        return value.rstrip("/")

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"redis", "rediss"} or not parsed.hostname:
            raise ValueError("redis_url must use the redis or rediss scheme")
        if parsed.fragment:
            raise ValueError("redis_url must not contain a fragment")
        return value

    @field_validator("email_public_origin")
    @classmethod
    def validate_email_public_origin(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError("email_public_origin must be an absolute origin without a path")
        return f"{parsed.scheme}://{parsed.netloc}"

    @field_validator("platform_webauthn_origins")
    @classmethod
    def validate_webauthn_origins(cls, origins: list[str]) -> list[str]:
        if not origins:
            raise ValueError("platform_webauthn_origins must not be empty")
        normalized: list[str] = []
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError("platform WebAuthn origins must be absolute origins")
            normalized.append(f"{parsed.scheme}://{parsed.netloc}")
        return normalized

    @field_validator("platform_webauthn_rp_id")
    @classmethod
    def validate_webauthn_rp_id(cls, value: str) -> str:
        if "://" in value or "/" in value or ":" in value or any(ch.isspace() for ch in value):
            raise ValueError("platform WebAuthn RP ID must be a hostname without scheme or port")
        return value.lower().rstrip(".")

    @field_validator("mfa_encryption_key", mode="before")
    @classmethod
    def normalize_mfa_key(cls, value: object) -> object:
        return None if value == "" else value

    @model_validator(mode="after")
    def validate_session_windows(self) -> "Settings":
        if self.session_touch_interval_seconds >= self.session_idle_timeout_minutes * 60:
            raise ValueError("session touch interval must be shorter than the idle timeout")
        if bool(self.email_smtp_username) != bool(self.email_smtp_password):
            raise ValueError("SMTP username and password must be configured together")
        if self.mfa_encryption_key is not None:
            try:
                Fernet(self.mfa_encryption_key.get_secret_value().encode("ascii"))
            except (ValueError, TypeError) as exc:
                raise ValueError("mfa_encryption_key must be a valid Fernet key") from exc
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached process settings (call ``get_settings.cache_clear()``
    in tests after mutating the environment)."""
    return Settings()


def validate_database_url(url: str) -> None:
    """Fail fast on malformed database URLs at startup."""
    if not url.startswith("postgresql+psycopg://"):
        raise ValueError("database_url must use the postgresql+psycopg scheme")
    try:
        PostgresDsn(url)  # raises on structural problems
    except Exception as exc:
        # Never include the URL: it may contain a password or other secret.
        raise ValueError("database_url is malformed") from exc


def validate_runtime_settings(settings: Settings) -> None:
    """Reject insecure production defaults while keeping local development usable."""
    if not settings.is_production:
        return

    parsed_database = urlsplit(settings.database_url)
    if not parsed_database.password or parsed_database.password in {
        "vepna_app",
        "password",
        "replace-with-a-local-api-password",
    }:
        raise ValueError("production database credentials must be explicitly configured")
    if not settings.cors_origins or any(
        urlsplit(origin).scheme != "https" for origin in settings.cors_origins
    ):
        raise ValueError("production CORS origins must be non-empty HTTPS origins")
    if settings.ai_enabled and settings.ai_provider == "fake":
        raise ValueError("the fake AI provider is not allowed in production")
    if settings.metrics_token is not None and len(settings.metrics_token.get_secret_value()) < 32:
        raise ValueError("the production metrics token must contain at least 32 characters")
    if settings.email_provider != "smtp":
        raise ValueError("production transactional email must use the SMTP provider")
    if not settings.email_smtp_host or urlsplit(settings.email_public_origin).scheme != "https":
        raise ValueError("production email requires an SMTP host and HTTPS public origin")
    if not settings.email_smtp_starttls:
        raise ValueError("production SMTP delivery must use STARTTLS")
    if settings.mfa_encryption_key is None:
        raise ValueError("production platform MFA requires an encryption key")
    if settings.platform_dev_access:
        raise ValueError("production must not enable platform development access")
    if settings.platform_webauthn_rp_id in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("production WebAuthn RP ID must not be localhost")
    if any(urlsplit(origin).scheme != "https" for origin in settings.platform_webauthn_origins):
        raise ValueError("production WebAuthn origins must use HTTPS")
    if any(
        not (
            (urlsplit(origin).hostname or "") == settings.platform_webauthn_rp_id
            or (urlsplit(origin).hostname or "").endswith(f".{settings.platform_webauthn_rp_id}")
        )
        for origin in settings.platform_webauthn_origins
    ):
        raise ValueError("production WebAuthn origins must be within the configured RP ID")
    if (
        settings.ai_provider == "openrouter"
        and settings.ai_base_url
        and urlsplit(settings.ai_base_url).scheme != "https"
    ):
        raise ValueError("OpenRouter overrides must use HTTPS in production")
    if settings.ai_enabled and settings.ai_provider == "ollama" and settings.ai_base_url:
        parsed_ai = urlsplit(settings.ai_base_url)
        hostname = parsed_ai.hostname or ""
        local_names = {"localhost", "ollama", "ai-server"}
        is_local_or_private = hostname in local_names
        try:
            address = ip_address(hostname)
        except ValueError:
            address = None
        if address is not None:
            # Link-local ranges include cloud metadata endpoints and are never
            # valid provider destinations. Loopback/private addresses are safe
            # only when the operator explicitly accepts private HTTP.
            if address.is_link_local or address.is_unspecified or address.is_multicast:
                raise ValueError("Ollama endpoint address is not allowed")
            is_local_or_private = address.is_loopback or address.is_private
        if parsed_ai.scheme == "http" and not is_local_or_private:
            raise ValueError("unencrypted Ollama endpoints must use a private address")
        if (
            parsed_ai.scheme == "http"
            and hostname not in local_names
            and address is not None
            and not address.is_loopback
            and not settings.ai_allow_insecure_private_network
        ):
            raise ValueError(
                "private-network HTTP for Ollama requires "
                "VEPNA_AI_ALLOW_INSECURE_PRIVATE_NETWORK=true"
            )
