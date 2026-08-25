"""Shared pytest fixtures. Unit tests require no external services."""

import os

import pytest


@pytest.fixture(autouse=True)
def _clean_ai_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate tests from developer environment variables."""
    for var in list(os.environ):
        if var.startswith("VEPNA_"):
            monkeypatch.delenv(var)
    from vepna.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _configure_logging() -> None:
    """Ensure the structlog pipeline is configured before any log emission,
    mirroring app startup; keeps output tidy and behavior deterministic."""
    from vepna.logging import configure_logging

    configure_logging(level="INFO", json_output=False)
