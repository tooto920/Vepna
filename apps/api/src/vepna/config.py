"""Application configuration.

All configuration comes from environment variables (12-factor). No secrets are
ever hard-coded. See .env.example for the full reference.
"""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, PostgresDsn, SecretStr, field_validator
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
    login_ip_limit_per_hour: int = Field(default=20, ge=1, le=1000)
    login_account_limit_per_hour: int = Field(default=10, ge=1, le=1000)

    # --- Redis ---------------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"

    # --- AI / inference (provider-agnostic; see vepna/ai/factory.py) ----------
    # fake | openrouter | ollama — never hard-code a provider in business logic.
    ai_provider: str = "fake"
    ai_model: str = Field(default="stealth/ox-alpha", min_length=1, max_length=200)
    ai_base_url: str | None = None  # overrides the provider default base URL
    ai_request_timeout_s: float = Field(default=60.0, gt=0, le=300)
    ai_max_attempts: int = Field(default=3, ge=1, le=10)  # total attempts per request
    ai_backoff_base_s: float = Field(default=0.5, ge=0, le=60)
    ai_backoff_max_s: float = Field(default=8.0, ge=0, le=300)
    ai_breaker_failure_threshold: int = Field(default=5, ge=1, le=100)
    ai_breaker_open_s: float = Field(default=30.0, ge=0, le=3600)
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
