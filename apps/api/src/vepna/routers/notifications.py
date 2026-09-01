"""Authenticated, membership-private notification endpoints."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select, update

from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.errors import NotFoundError
from vepna.models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])

NotificationLimit = Annotated[int, Query(ge=1, le=50)]
NotificationOffset = Annotated[int, Query(ge=0, le=10_000)]


class NotificationResponse(BaseModel):
    id: UUID
    type: str
    title: str
    body: str
    related_entity_type: str | None
    related_entity_id: UUID | None
    created_at: datetime
    read_at: datetime | None


class UnreadCountResponse(BaseModel):
    unread_count: int


def _response(notification: Notification) -> NotificationResponse:
    return NotificationResponse(
        id=notification.id,
        type=notification.type,
        title=notification.title,
        body=notification.body,
        related_entity_type=notification.related_entity_type,
        related_entity_id=notification.related_entity_id,
        created_at=notification.created_at,
        read_at=notification.read_at,
    )


@router.get("", response_model=list[NotificationResponse])
async def list_notifications(
    principal: CurrentPrincipal,
    limit: NotificationLimit = 20,
    offset: NotificationOffset = 0,
) -> list[NotificationResponse]:
    async with db_session(principal.organization_id, principal.user_id) as session:
        rows = (
            await session.scalars(
                select(Notification)
                .where(
                    Notification.organization_id == principal.organization_id,
                    Notification.recipient_membership_id == principal.user_id,
                )
                .order_by(Notification.created_at.desc(), Notification.id.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
    return [_response(notification) for notification in rows]


@router.get("/unread-count", response_model=UnreadCountResponse)
async def unread_count(principal: CurrentPrincipal) -> UnreadCountResponse:
    async with db_session(principal.organization_id, principal.user_id) as session:
        count = await session.scalar(
            select(func.count(Notification.id)).where(
                Notification.organization_id == principal.organization_id,
                Notification.recipient_membership_id == principal.user_id,
                Notification.read_at.is_(None),
            )
        )
    return UnreadCountResponse(unread_count=int(count or 0))


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
async def mark_notification_read(
    notification_id: UUID,
    principal: CurrentPrincipal,
) -> NotificationResponse:
    async with db_session(principal.organization_id, principal.user_id) as session:
        notification = await session.scalar(
            select(Notification)
            .where(
                Notification.organization_id == principal.organization_id,
                Notification.recipient_membership_id == principal.user_id,
                Notification.id == notification_id,
            )
            .with_for_update()
        )
        if notification is None:
            raise NotFoundError()
        if notification.read_at is None:
            notification.read_at = datetime.now(UTC)
    return _response(notification)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_notifications_read(principal: CurrentPrincipal) -> Response:
    async with db_session(principal.organization_id, principal.user_id) as session:
        await session.execute(
            update(Notification)
            .where(
                Notification.organization_id == principal.organization_id,
                Notification.recipient_membership_id == principal.user_id,
                Notification.read_at.is_(None),
            )
            .values(read_at=datetime.now(UTC))
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
