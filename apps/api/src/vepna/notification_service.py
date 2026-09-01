"""Transactional notification emission for the first learning workflow."""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from vepna.models import (
    Assignment,
    ClassMembership,
    Membership,
    Notification,
    Submission,
    TeacherClassAssignment,
)


async def _insert_notifications(
    session: AsyncSession,
    *,
    organization_id: UUID,
    recipients: Iterable[UUID],
    notification_type: str,
    title: str,
    body: str,
    related_entity_type: str,
    related_entity_id: UUID,
    event_key: str,
) -> None:
    """Insert one notification per recipient and ignore retry duplicates."""
    recipient_ids = sorted(set(recipients), key=str)
    if not recipient_ids:
        return
    for recipient_id in recipient_ids:
        # PostgreSQL also applies the SELECT policy while resolving an
        # ON CONFLICT target. Scope that check to the destination membership;
        # the value is server-derived and transaction-local.
        await session.execute(
            text("SELECT set_config('app.membership_id', :membership_id, true)"),
            {"membership_id": str(recipient_id)},
        )
        values = {
            "organization_id": organization_id,
            "recipient_membership_id": recipient_id,
            "type": notification_type,
            "title": title[:200],
            "body": body[:1000],
            "related_entity_type": related_entity_type,
            "related_entity_id": related_entity_id,
            "dedupe_key": event_key,
        }
        statement = (
            insert(Notification)
            .values(values)
            .on_conflict_do_nothing(constraint="uq_notifications_recipient_dedupe")
        )
        await session.execute(statement)


async def notify_assignment_published(
    session: AsyncSession,
    assignment: Assignment,
) -> None:
    recipients = (
        await session.scalars(
            select(ClassMembership.student_user_id)
            .join(
                Membership,
                (Membership.organization_id == ClassMembership.organization_id)
                & (Membership.user_id == ClassMembership.student_user_id),
            )
            .where(
                ClassMembership.organization_id == assignment.organization_id,
                ClassMembership.class_id == assignment.class_id,
                Membership.is_active.is_(True),
                Membership.role == "STUDENT",
            )
        )
    ).all()
    await _insert_notifications(
        session,
        organization_id=assignment.organization_id,
        recipients=recipients,
        notification_type="ASSIGNMENT_PUBLISHED",
        title=f"Nové zadání: {assignment.title}",
        body="Ve vaší třídě bylo publikováno nové zadání.",
        related_entity_type="ASSIGNMENT",
        related_entity_id=assignment.id,
        event_key=f"assignment-published:{assignment.id}",
    )


async def notify_submission_created(
    session: AsyncSession,
    assignment: Assignment,
    submission: Submission,
    student_name: str,
) -> None:
    recipients = (
        await session.scalars(
            select(TeacherClassAssignment.teacher_user_id)
            .join(
                Membership,
                (Membership.organization_id == TeacherClassAssignment.organization_id)
                & (Membership.user_id == TeacherClassAssignment.teacher_user_id),
            )
            .where(
                TeacherClassAssignment.organization_id == assignment.organization_id,
                TeacherClassAssignment.class_id == assignment.class_id,
                TeacherClassAssignment.can_edit.is_(True),
                Membership.is_active.is_(True),
                Membership.role == "TEACHER",
            )
        )
    ).all()
    await _insert_notifications(
        session,
        organization_id=assignment.organization_id,
        recipients=recipients,
        notification_type="SUBMISSION_CREATED",
        title=f"Nové odevzdání: {assignment.title}",
        body=f"{student_name} odevzdal/a pokus č. {submission.attempt_no}.",
        related_entity_type="ASSIGNMENT",
        related_entity_id=assignment.id,
        event_key=f"submission-created:{submission.id}",
    )


async def notify_submission_graded(
    session: AsyncSession,
    assignment: Assignment,
    submission: Submission,
) -> None:
    score = (
        f" Výsledek: {submission.score_percent} %." if submission.score_percent is not None else ""
    )
    await _insert_notifications(
        session,
        organization_id=assignment.organization_id,
        recipients=(submission.student_user_id,),
        notification_type="SUBMISSION_GRADED",
        title=f"Hodnocení je připravené: {assignment.title}",
        body=f"Vaše odevzdání bylo ohodnoceno.{score}",
        related_entity_type="ASSIGNMENT",
        related_entity_id=assignment.id,
        event_key=f"submission-graded:{submission.id}",
    )
