"""Vendor-neutral transactional email boundary.

Business code supplies a small, privacy-minimized message. Providers only
report states they can actually know: accepted by the local transport or
failed. They never claim mailbox delivery.
"""

from __future__ import annotations

import asyncio
import html
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from functools import lru_cache
from typing import Literal, Protocol
from urllib.parse import urlencode

from vepna.config import Settings, get_settings
from vepna.logging import get_logger

logger = get_logger(__name__)
DeliveryStatus = Literal["ACCEPTED", "FAILED"]


@dataclass(frozen=True, slots=True)
class TransactionalMessage:
    recipient: str
    subject: str
    text: str
    html: str


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    status: DeliveryStatus
    error_code: str | None = None


class EmailProvider(Protocol):
    async def send(self, message: TransactionalMessage) -> DeliveryResult: ...


class MemoryEmailProvider:
    """Deterministic process-local transport for automated tests only."""

    def __init__(self) -> None:
        self.messages: list[TransactionalMessage] = []

    async def send(self, message: TransactionalMessage) -> DeliveryResult:
        self.messages.append(message)
        return DeliveryResult(status="ACCEPTED")


class DisabledEmailProvider:
    async def send(self, message: TransactionalMessage) -> DeliveryResult:
        del message
        return DeliveryResult(status="FAILED", error_code="provider_disabled")


class SmtpEmailProvider:
    """Small generic SMTP adapter; secrets remain in process configuration."""

    def __init__(self, settings: Settings) -> None:
        if not settings.email_smtp_host:
            raise ValueError("email_smtp_host is required for the SMTP provider")
        self._settings = settings
        self._host = settings.email_smtp_host

    def _send_sync(self, message: TransactionalMessage) -> None:
        settings = self._settings
        mail = EmailMessage()
        mail["From"] = f"{settings.email_from_name} <{settings.email_from_address}>"
        mail["To"] = message.recipient
        mail["Subject"] = message.subject
        mail.set_content(message.text)
        mail.add_alternative(message.html, subtype="html")
        with smtplib.SMTP(
            self._host,
            settings.email_smtp_port,
            timeout=settings.email_smtp_timeout_seconds,
        ) as client:
            if settings.email_smtp_starttls:
                client.starttls()
            if settings.email_smtp_username and settings.email_smtp_password:
                client.login(
                    settings.email_smtp_username,
                    settings.email_smtp_password.get_secret_value(),
                )
            client.send_message(mail)

    async def send(self, message: TransactionalMessage) -> DeliveryResult:
        try:
            await asyncio.wait_for(
                asyncio.to_thread(self._send_sync, message),
                timeout=self._settings.email_smtp_timeout_seconds + 1,
            )
        except (OSError, smtplib.SMTPException, TimeoutError) as exc:
            error_code = type(exc).__name__[:64]
            logger.warning("transactional_email_failed", error_code=error_code)
            return DeliveryResult(status="FAILED", error_code=error_code)
        return DeliveryResult(status="ACCEPTED")


@lru_cache(maxsize=1)
def get_email_provider() -> EmailProvider:
    settings = get_settings()
    if settings.email_provider == "smtp":
        return SmtpEmailProvider(settings)
    if settings.email_provider == "disabled":
        return DisabledEmailProvider()
    return MemoryEmailProvider()


def reset_email_provider() -> None:
    get_email_provider.cache_clear()


def _fragment_url(path: str, values: dict[str, str]) -> str:
    """Build a configured-origin URL whose secret never reaches HTTP logs/referrers."""
    origin = get_settings().email_public_origin.rstrip("/")
    return f"{origin}{path}#{urlencode(values)}"


def _layout(*, heading: str, body: str, action: str | None, action_url: str | None) -> str:
    button = ""
    if action and action_url:
        button = (
            '<p style="margin:28px 0"><a href="'
            + html.escape(action_url, quote=True)
            + '" style="background:#5b4cf0;color:#fff;text-decoration:none;'
            'padding:12px 18px;border-radius:10px;font-weight:700">'
            + html.escape(action)
            + "</a></p>"
        )
    return (
        '<!doctype html><html lang="cs"><body style="margin:0;background:#f5f5f7;'
        'font-family:Arial,sans-serif;color:#19181f"><main style="max-width:560px;'
        'margin:32px auto;background:#fff;padding:32px;border-radius:16px">'
        '<p style="font-weight:800;color:#5b4cf0">Vepna</p><h1 style="font-size:24px">'
        + html.escape(heading)
        + '</h1><p style="line-height:1.65">'
        + html.escape(body)
        + "</p>"
        + button
        + '<p style="font-size:13px;color:#666">Pokud jste tuto akci neočekávali, '
        "zprávu ignorujte nebo kontaktujte správce školy.</p></main></body></html>"
    )


def invitation_message(
    *,
    recipient: str,
    organization_name: str,
    organization_slug: str,
    token: str,
    expires_hours: int,
) -> TransactionalMessage:
    url = _fragment_url("/activate", {"org": organization_slug, "token": token})
    body = (
        f"Správce školy {organization_name} vás pozval do Vepny. "
        f"Odkaz platí {expires_hours} hodin a lze jej použít pouze jednou."
    )
    return TransactionalMessage(
        recipient=recipient,
        subject=f"Pozvánka do Vepny — {organization_name}",
        text=f"{body}\n\nAktivovat účet: {url}",
        html=_layout(
            heading="Dokončete aktivaci účtu", body=body, action="Aktivovat účet", action_url=url
        ),
    )


def password_reset_message(
    *,
    recipient: str,
    organization_name: str,
    organization_slug: str,
    token: str,
    expires_minutes: int,
) -> TransactionalMessage:
    url = _fragment_url("/reset-password", {"org": organization_slug, "token": token})
    body = (
        f"Obdrželi jsme žádost o změnu hesla k účtu ve škole {organization_name}. "
        f"Odkaz platí {expires_minutes} minut a lze jej použít pouze jednou."
    )
    return TransactionalMessage(
        recipient=recipient,
        subject="Obnovení hesla ve Vepně",
        text=f"{body}\n\nNastavit nové heslo: {url}",
        html=_layout(
            heading="Nastavte si nové heslo", body=body, action="Změnit heslo", action_url=url
        ),
    )


def security_notice_message(*, recipient: str, heading: str, body: str) -> TransactionalMessage:
    return TransactionalMessage(
        recipient=recipient,
        subject=f"Vepna: {heading}",
        text=f"{heading}\n\n{body}",
        html=_layout(heading=heading, body=body, action=None, action_url=None),
    )
