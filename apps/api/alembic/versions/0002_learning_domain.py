"""Create the first learning workflow domain tables.

The tables deliberately carry organization_id even when a parent already has
one. Composite foreign keys make accidental cross-tenant links impossible at
the database boundary, while RLS provides fail-closed reads and writes.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0002_learning_domain"
down_revision: Union[str, None] = "0001_identity_tenancy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid() -> postgresql.UUID:
    return postgresql.UUID(as_uuid=True)


def _jsonb() -> postgresql.JSONB:
    return postgresql.JSONB()


def upgrade() -> None:
    op.create_table(
        "school_classes",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("academic_year", sa.String(length=9), nullable=False),
        sa.Column("created_by_user_id", _uuid(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "created_by_user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            name="fk_school_classes_creator_membership",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_school_classes_org_id"),
        sa.UniqueConstraint(
            "organization_id", "name", "academic_year", name="uq_school_classes_name_year"
        ),
    )
    op.create_index("ix_school_classes_org_active", "school_classes", ["organization_id", "archived_at"])

    op.create_table(
        "class_memberships",
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("class_id", _uuid(), nullable=False),
        sa.Column("student_user_id", _uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["organization_id", "class_id"],
            ["school_classes.organization_id", "school_classes.id"],
            ondelete="CASCADE",
            name="fk_class_memberships_class",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "student_user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_class_memberships_student_membership",
        ),
        sa.PrimaryKeyConstraint("organization_id", "class_id", "student_user_id"),
    )
    op.create_index(
        "ix_class_memberships_org_student", "class_memberships", ["organization_id", "student_user_id"]
    )

    op.create_table(
        "teacher_class_assignments",
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("class_id", _uuid(), nullable=False),
        sa.Column("teacher_user_id", _uuid(), nullable=False),
        sa.Column("can_edit", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["organization_id", "class_id"],
            ["school_classes.organization_id", "school_classes.id"],
            ondelete="CASCADE",
            name="fk_teacher_assignments_class",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "teacher_user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_teacher_assignments_teacher_membership",
        ),
        sa.PrimaryKeyConstraint("organization_id", "class_id", "teacher_user_id"),
    )
    op.create_index(
        "ix_teacher_assignments_org_teacher",
        "teacher_class_assignments",
        ["organization_id", "teacher_user_id"],
    )

    op.create_table(
        "courses",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="PUBLISHED"),
        sa.Column("created_by_user_id", _uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "created_by_user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            name="fk_courses_creator_membership",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_courses_org_id"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')", name="ck_courses_status"
        ),
    )
    op.create_index("ix_courses_org_status", "courses", ["organization_id", "status"])

    op.create_table(
        "lessons",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("course_id", _uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("content", _jsonb(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["organization_id", "course_id"],
            ["courses.organization_id", "courses.id"],
            ondelete="CASCADE",
            name="fk_lessons_course",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_lessons_org_id"),
        sa.UniqueConstraint(
            "organization_id", "course_id", "position", name="uq_lessons_course_position"
        ),
        sa.CheckConstraint("position > 0", name="ck_lessons_position_positive"),
        sa.CheckConstraint(
            "estimated_minutes BETWEEN 1 AND 600", name="ck_lessons_estimated_minutes"
        ),
    )
    op.create_index("ix_lessons_org_course", "lessons", ["organization_id", "course_id", "position"])

    op.create_table(
        "assignments",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("class_id", _uuid(), nullable=False),
        sa.Column("lesson_id", _uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("instructions", sa.String(length=4000), nullable=False, server_default=""),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", _uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["organization_id", "class_id"],
            ["school_classes.organization_id", "school_classes.id"],
            ondelete="CASCADE",
            name="fk_assignments_class",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "lesson_id"],
            ["lessons.organization_id", "lessons.id"],
            ondelete="CASCADE",
            name="fk_assignments_lesson",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "created_by_user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            name="fk_assignments_creator_membership",
        ),
        sa.UniqueConstraint("organization_id", "id", name="uq_assignments_org_id"),
    )
    op.create_index("ix_assignments_org_class_due", "assignments", ["organization_id", "class_id", "due_at"])

    op.create_table(
        "submissions",
        sa.Column("id", _uuid(), primary_key=True, nullable=False),
        sa.Column("organization_id", _uuid(), nullable=False),
        sa.Column("assignment_id", _uuid(), nullable=False),
        sa.Column("student_user_id", _uuid(), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=65536), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="SUBMITTED"),
        sa.Column("score_percent", sa.Integer(), nullable=True),
        sa.Column("feedback", _jsonb(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(
            ["organization_id", "assignment_id"],
            ["assignments.organization_id", "assignments.id"],
            ondelete="CASCADE",
            name="fk_submissions_assignment",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "student_user_id"],
            ["memberships.organization_id", "memberships.user_id"],
            ondelete="CASCADE",
            name="fk_submissions_student_membership",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "assignment_id",
            "student_user_id",
            "attempt_no",
            name="uq_submissions_attempt",
        ),
        sa.CheckConstraint("attempt_no > 0", name="ck_submissions_attempt_positive"),
        sa.CheckConstraint(
            "status IN ('SUBMITTED', 'GRADED', 'RETURNED')", name="ck_submissions_status"
        ),
        sa.CheckConstraint(
            "score_percent IS NULL OR score_percent BETWEEN 0 AND 100",
            name="ck_submissions_score_range",
        ),
    )
    op.create_index(
        "ix_submissions_org_student", "submissions", ["organization_id", "student_user_id", "submitted_at"]
    )
    op.create_index(
        "ix_submissions_org_assignment",
        "submissions",
        ["organization_id", "assignment_id", "submitted_at"],
    )

    tenant_tables = (
        "school_classes",
        "class_memberships",
        "teacher_class_assignments",
        "courses",
        "lessons",
        "assignments",
        "submissions",
    )
    for table in tenant_tables:
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""CREATE POLICY {table}_tenant_isolation ON {table}
                USING (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))
                WITH CHECK (organization_id::text = NULLIF(current_setting('app.org_id', true), ''))"""
            )
        )

    op.execute(
        sa.text(
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'vepna_app') THEN
                    GRANT SELECT, INSERT, UPDATE ON
                        school_classes, class_memberships, teacher_class_assignments,
                        courses, lessons, assignments, submissions TO vepna_app;
                END IF;
            END $$"""
        )
    )


def downgrade() -> None:
    for table in (
        "submissions",
        "assignments",
        "lessons",
        "courses",
        "teacher_class_assignments",
        "class_memberships",
        "school_classes",
    ):
        op.drop_table(table)
