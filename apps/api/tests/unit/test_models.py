from vepna.models import (
    AiConversation,
    AiMessage,
    AiUsage,
    Assignment,
    AuditLog,
    AuthSession,
    Base,
    ClassMembership,
    Course,
    Lesson,
    MemberActivationToken,
    Membership,
    Notification,
    Organization,
    SchoolClass,
    Submission,
    TeacherClassAssignment,
    User,
)


def test_identity_metadata_contains_expected_tables_and_tenant_keys() -> None:
    assert set(Base.metadata.tables) == {
        "organizations",
        "users",
        "memberships",
        "sessions",
        "audit_logs",
        "school_classes",
        "class_memberships",
        "teacher_class_assignments",
        "courses",
        "lessons",
        "assignments",
        "submissions",
        "ai_conversations",
        "ai_messages",
        "ai_usage",
        "notifications",
        "member_activation_tokens",
        "platform_operators",
        "platform_user_controls",
        "platform_audit_events",
        "password_reset_tokens",
        "platform_mfa_factors",
        "platform_mfa_recovery_codes",
        "platform_credentials",
        "platform_webauthn_challenges",
    }
    assert "organization_id" in Membership.__table__.c
    assert "organization_id" in AuthSession.__table__.c
    assert AuthSession.__table__.c.csrf_token_hash.nullable is False
    assert any(
        constraint.name == "fk_sessions_active_membership"
        for constraint in AuthSession.__table__.foreign_key_constraints
    )
    assert "organization_id" in AuditLog.__table__.c
    assert User.__table__.c.email.unique is True
    assert Organization.__table__.c.slug.unique is True
    assert SchoolClass.__table__.c.organization_id.nullable is False
    assert ClassMembership.__table__.c.organization_id.primary_key is True
    assert TeacherClassAssignment.__table__.c.organization_id.primary_key is True
    assert Course.__table__.c.organization_id.nullable is False
    assert Lesson.__table__.c.organization_id.nullable is False
    assert Assignment.__table__.c.organization_id.nullable is False
    assert Assignment.__table__.c.status.nullable is False
    assert "published_at" in Assignment.__table__.c
    assert Submission.__table__.c.organization_id.nullable is False
    assert "reviewed_by_user_id" in Submission.__table__.c
    assert "reviewed_at" in Submission.__table__.c
    assert AiConversation.__table__.c.organization_id.nullable is False
    assert AiConversation.__table__.c.owner_user_id.nullable is False
    assert AiMessage.__table__.c.organization_id.nullable is False
    assert AiUsage.__table__.c.organization_id.nullable is False
    assert Notification.__table__.c.organization_id.nullable is False
    assert Notification.__table__.c.recipient_membership_id.nullable is False
    assert Notification.__table__.c.read_at.nullable is True
    assert MemberActivationToken.__table__.c.organization_id.nullable is False
    assert MemberActivationToken.__table__.c.token_hash.unique is True
    assert Membership.__table__.c.activated_at.nullable is True
    assert Membership.__table__.c.deactivated_at.nullable is True
