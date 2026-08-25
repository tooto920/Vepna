"""Application configuration.

All configuration comes from environment variables (12-factor). No secrets are
ever hard-coded. See .env.example for the full reference.
"""

from functools import lru_cache

from pydantic import Field, PostgresDsn, SecretStr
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
    environment: str = "dev"
    log_level: str = "INFO"
    log_json: bool = False
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # --- Database ------------------------------------------------------------
    database_url: str = "postgresql+psycopg://vepna_app:vepna_app@localhost:5432/vepna"

    # --- Redis ---------------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"

    # --- AI / inference (provider-agnostic; see vepna/ai/factory.py) ----------
    # fake | openrouter | ollama — never hard-code a provider in business logic.
    ai_provider: str = "fake"
    ai_model: str = "stealth/ox-alpha"
    ai_base_url: str | None = None  # overrides the provider default base URL
    ai_request_timeout_s: float = 60.0
    ai_max_attempts: int = 3  # total attempts per request (bounded retries)
    ai_backoff_base_s: float = 0.5
    ai_backoff_max_s: float = 8.0
    ai_breaker_failure_threshold: int = 5
    ai_breaker_open_s: float = 30.0
    openrouter_api_key: SecretStr | None = None  # env only — never logged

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
        raise ValueError(f"database_url must use the postgresql+psycopg scheme, got: {url!r}")
    PostgresDsn(url)  # raises on structural problems
