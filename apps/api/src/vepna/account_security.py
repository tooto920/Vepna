"""Delivery and cryptographic helpers for account lifecycle workflows."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update

from vepna.config import get_settings
from vepna.db import db_session
from vepna.emailing import (
    get_email_provider,
    invitation_message,
    password_reset_message,
    security_notice_message,
)
from vepna.models import (
    AuditLog,
    MemberActivationToken,
    Membership,
    Organization,
    PasswordResetToken,
    User,
)


def privacy_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_security_token() -> str:
    return secrets.token_urlsafe(32)


async def deliver_invitation(
    *,
    organization_id: UUID,
    organization_name: str,
    organization_slug: str,
    token_id: UUID,
    raw_token: str,
    recipient: str,
) -> None:
    settings = get_settings()
    result = await get_email_provider().send(
        invitation_message(
            recipient=recipient,
            organization_name=organization_name,
            organization_slug=organization_slug,
            token=raw_token,
            expires_hours=settings.member_activation_ttl_hours,
        )
    )
    async with db_session(organization_id) as session:
        token = await session.scalar(
            select(MemberActivationToken).where(
                MemberActivationToken.organization_id == organization_id,
                MemberActivationToken.id == token_id,
            )
        )
        if token is None:
            return
        token.delivery_status = result.status
        token.delivery_last_attempt_at = datetime.now(UTC)
        token.delivery_error_code = result.error_code
        session.add(
            AuditLog(
                organization_id=organization_id,
                action=(
                    "member.invitation_sent"
                    if result.status == "ACCEPTED"
                    else "member.invitation_failed"
                ),
                resource_type="membership",
                resource_id=str(token.user_id),
                event_metadata={"transport_status": result.status},
            )
        )


async def deliver_password_reset(
    *,
    organization_id: UUID,
    organization_name: str,
    organization_slug: str,
    token_id: UUID,
    raw_token: str,
    recipient: str,
) -> None:
    settings = get_settings()
    result = await get_email_provider().send(
        password_reset_message(
            recipient=recipient,
            organization_name=organization_name,
            organization_slug=organization_slug,
            token=raw_token,
            expires_minutes=settings.password_reset_ttl_minutes,
        )
    )
    async with db_session(organization_id) as session:
        token = await session.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.organization_id == organization_id,
                PasswordResetToken.id == token_id,
            )
        )
        if token is None:
            return
        token.delivery_status = result.status
        token.delivery_last_attempt_at = datetime.now(UTC)
        token.delivery_error_code = result.error_code
        session.add(
            AuditLog(
                organization_id=organization_id,
                action=(
                    "account.password_reset_email_accepted"
                    if result.status == "ACCEPTED"
                    else "account.password_reset_email_failed"
                ),
                resource_type="user",
                resource_id=str(token.user_id),
                event_metadata={"transport_status": result.status},
            )
        )


async def process_password_reset_request(*, email: str) -> None:
    """Resolve and deliver recovery asynchronously to keep HTTP responses uniform."""
    settings = get_settings()
    async with db_session() as session:
        organizations = (
            await session.scalars(
                select(Organization)
                .where(Organization.status == "ACTIVE")
                .order_by(Organization.id)
            )
        ).all()

    for organization in organizations:
        raw_token: str | None = None
        token_id: UUID | None = None
        async with db_session(organization.id) as session:
            row = (
                await session.execute(
                    select(User, Membership)
                    .join(Membership, Membership.user_id == User.id)
                    .where(
                        User.email == email,
                        User.is_active.is_(True),
                        Membership.organization_id == organization.id,
                        Membership.is_active.is_(True),
                        Membership.activated_at.is_not(None),
                    )
                )
            ).one_or_none()
            if row is None:
                continue
            user, _membership = row
            now = datetime.now(UTC)
            await session.execute(
                update(PasswordResetToken)
                .where(
                    PasswordResetToken.organization_id == organization.id,
                    PasswordResetToken.user_id == user.id,
                    PasswordResetToken.used_at.is_(None),
                    PasswordResetToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            raw_token = new_security_token()
            token = PasswordResetToken(
                organization_id=organization.id,
                user_id=user.id,
                token_hash=bytes.fromhex(privacy_hash(raw_token)),
                expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes),
            )
            session.add(token)
            await session.flush()
            token_id = token.id
            session.add(
                AuditLog(
                    organization_id=organization.id,
                    action="account.password_reset_requested",
                    resource_type="user",
                    resource_id=str(user.id),
                    event_metadata={},
                )
            )
        if raw_token is not None and token_id is not None:
            await deliver_password_reset(
                organization_id=organization.id,
                organization_name=organization.name,
                organization_slug=organization.slug,
                token_id=token_id,
                raw_token=raw_token,
                recipient=email,
            )


async def deliver_security_notice(*, recipient: str, heading: str, body: str) -> None:
    """Best-effort notice. Failure must never undo a completed security change."""
    await get_email_provider().send(
        security_notice_message(recipient=recipient, heading=heading, body=body)
    )
