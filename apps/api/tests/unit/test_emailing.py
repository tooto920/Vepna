from cryptography.fernet import Fernet

from vepna.config import Settings, validate_runtime_settings
from vepna.emailing import (
    MemoryEmailProvider,
    TransactionalMessage,
    invitation_message,
    password_reset_message,
)


async def test_memory_provider_is_deterministic_and_reports_only_acceptance() -> None:
    provider = MemoryEmailProvider()
    message = TransactionalMessage(
        recipient="student@example.test",
        subject="Test",
        text="Plain",
        html="<p>Plain</p>",
    )
    result = await provider.send(message)
    assert result.status == "ACCEPTED"
    assert provider.messages == [message]


def test_security_links_use_configured_origin_and_fragment(monkeypatch) -> None:
    monkeypatch.setenv("VEPNA_EMAIL_PUBLIC_ORIGIN", "https://school.example.test")
    from vepna.config import get_settings

    get_settings.cache_clear()
    invitation = invitation_message(
        recipient="student@example.test",
        organization_name="Testovací škola",
        organization_slug="test-school",
        token="opaque-secret-token",
        expires_hours=48,
    )
    reset = password_reset_message(
        recipient="student@example.test",
        organization_name="Testovací škola",
        organization_slug="test-school",
        token="different-reset-token",
        expires_minutes=30,
    )
    assert "https://school.example.test/activate#" in invitation.text
    assert "https://school.example.test/reset-password#" in reset.text
    assert "?token=" not in invitation.text
    assert "?token=" not in reset.text


def test_production_email_and_mfa_configuration_fail_closed() -> None:
    base = {
        "environment": "production",
        "database_url": "postgresql+psycopg://vepna_app:strong-password@db.test:5432/vepna",
        "cors_origins": ["https://app.example.test"],
        "ai_enabled": False,
        "email_public_origin": "https://app.example.test",
    }
    try:
        validate_runtime_settings(Settings(**base))
    except ValueError as exc:
        assert "email" in str(exc)
    else:
        raise AssertionError("production must reject the memory email provider")

    settings = Settings(
        **base,
        email_provider="smtp",
        email_smtp_host="smtp.example.test",
        email_smtp_starttls=True,
        mfa_encryption_key=Fernet.generate_key().decode(),
        platform_webauthn_rp_id="example.test",
        platform_webauthn_origins=["https://app.example.test"],
    )
    validate_runtime_settings(settings)
