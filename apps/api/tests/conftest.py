"""Shared pytest fixtures. Unit tests require no external services."""

import asyncio
import os
import sys

import pytest

# psycopg's async driver does not support Windows' default Proactor loop.
# Configure the supported policy before pytest-asyncio creates any test loops.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(autouse=True)
def _clean_ai_env(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Isolate tests from developer environment variables."""
    preserved = (
        {
            "VEPNA_DEV_SEED_PASSWORD",
            "VEPNA_TEST_DATABASE_URL",
            "VEPNA_REDIS_URL",
        }
        if request.node.get_closest_marker("integration") is not None
        else set()
    )
    for var in list(os.environ):
        if var.startswith("VEPNA_") and var not in preserved:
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
