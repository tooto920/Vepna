from vepna.models import (
    Assignment,
    AuditLog,
    AuthSession,
    Base,
    ClassMembership,
    Course,
    Lesson,
    Membership,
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
    }
    assert "organization_id" in Membership.__table__.c
    assert "organization_id" in AuthSession.__table__.c
    assert "organization_id" in AuditLog.__table__.c
    assert User.__table__.c.email.unique is True
    assert Organization.__table__.c.slug.unique is True
    assert SchoolClass.__table__.c.organization_id.nullable is False
    assert ClassMembership.__table__.c.organization_id.primary_key is True
    assert TeacherClassAssignment.__table__.c.organization_id.primary_key is True
    assert Course.__table__.c.organization_id.nullable is False
    assert Lesson.__table__.c.organization_id.nullable is False
    assert Assignment.__table__.c.organization_id.nullable is False
    assert Submission.__table__.c.organization_id.nullable is False
