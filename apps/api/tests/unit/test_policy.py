from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from vepna.auth import SessionPrincipal
from vepna.errors import ForbiddenError, NotFoundError
from vepna.policy import require_role, require_same_organization, require_user_visibility


@pytest.fixture
def principal() -> SessionPrincipal:
    return SessionPrincipal(
        uuid4(), uuid4(), uuid4(), "STUDENT", datetime.now(UTC) + timedelta(hours=1)
    )


def test_cross_tenant_access_is_hidden_as_not_found(principal: SessionPrincipal) -> None:
    with pytest.raises(NotFoundError):
        require_same_organization(principal, uuid4())


def test_same_tenant_access_is_allowed(principal: SessionPrincipal) -> None:
    require_same_organization(principal, principal.organization_id)


def test_role_policy_denies_by_default(principal: SessionPrincipal) -> None:
    with pytest.raises(ForbiddenError):
        require_role(principal, {"SCHOOL_ADMIN"})


def test_role_policy_does_not_trust_similar_role_names(principal: SessionPrincipal) -> None:
    with pytest.raises(ForbiddenError):
        require_role(principal, {"student-admin", "ADMIN"})


def test_student_cannot_read_another_students_records(principal: SessionPrincipal) -> None:
    with pytest.raises(NotFoundError):
        require_user_visibility(principal, uuid4())


def test_staff_can_read_user_scoped_records_within_their_tenant(
    principal: SessionPrincipal,
) -> None:
    staff = SessionPrincipal(
        principal.session_id,
        principal.user_id,
        principal.organization_id,
        "TEACHER",
        principal.expires_at,
    )
    require_user_visibility(staff, uuid4())
