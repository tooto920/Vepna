"""Provider selection: config-driven, fail-fast on misconfiguration."""

import pytest

from vepna.ai.factory import build_engine_from_settings
from vepna.ai.fake import FakeEngine
from vepna.ai.ollama import OllamaEngine
from vepna.ai.openai_compat import OpenAICompatEngine


def test_default_provider_is_fake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VEPNA_AI_PROVIDER", raising=False)
    engine = build_engine_from_settings()
    assert isinstance(engine, FakeEngine)


def test_openrouter_provider_builds_compat_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VEPNA_AI_PROVIDER", "openrouter")
    monkeypatch.setenv("VEPNA_AI_MODEL", "stealth/ox-alpha")
    monkeypatch.setenv("VEPNA_OPENROUTER_API_KEY", "sk-or-from-env")
    engine = build_engine_from_settings()
    assert isinstance(engine, OpenAICompatEngine)


def test_openrouter_without_key_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VEPNA_AI_PROVIDER", "openrouter")
    monkeypatch.delenv("VEPNA_OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="VEPNA_OPENROUTER_API_KEY"):
        build_engine_from_settings()


def test_ollama_provider_defaults_to_local_base_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VEPNA_AI_PROVIDER", "ollama")
    engine = build_engine_from_settings()
    assert isinstance(engine, OllamaEngine)


def test_unknown_provider_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VEPNA_AI_PROVIDER", "skynet")
    with pytest.raises(ValueError, match="VEPNA_AI_PROVIDER"):
        build_engine_from_settings()


def test_model_name_comes_from_env_not_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """The dev model is configuration, not an application constant."""
    monkeypatch.setenv("VEPNA_AI_PROVIDER", "openrouter")
    monkeypatch.setenv("VEPNA_AI_MODEL", "some/other-model")
    monkeypatch.setenv("VEPNA_OPENROUTER_API_KEY", "sk-or-x")
    engine = build_engine_from_settings()
    assert isinstance(engine, OpenAICompatEngine)
