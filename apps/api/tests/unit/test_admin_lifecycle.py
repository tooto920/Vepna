"""Pure validation and lifecycle semantics for school administration."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from vepna.models import Membership, User
from vepna.routers.admin import (
    BulkMemberRequest,
    ProvisionMemberRequest,
    _member_status,
)
from vepna.routers.auth import ActivateMemberRequest, ChangePasswordRequest
from vepna.routers.classes import BulkClassMembersRequest


def _identity(
    *, active_user: bool, active_membership: bool, activated: bool
) -> tuple[User, Membership]:
    now = datetime.now(UTC)
    user_id = uuid4()
    user = User(
        id=user_id,
        email=f"{user_id}@example.test",
        password_hash="unused",
        display_name="Testovací člen",
        is_active=active_user,
    )
    membership = Membership(
        organization_id=uuid4(),
        user_id=user_id,
        role="STUDENT",
        is_active=active_membership,
        activated_at=now if activated else None,
    )
    return user, membership


@pytest.mark.parametrize(
    ("active_user", "active_membership", "activated", "expected"),
    [
        (True, True, True, "ACTIVE"),
        (False, True, False, "PROVISIONED"),
        (True, True, False, "PROVISIONED"),
        (True, False, True, "DEACTIVATED"),
    ],
)
def test_member_status_is_derived_without_client_authority(
    active_user: bool, active_membership: bool, activated: bool, expected: str
) -> None:
    assert (
        _member_status(
            *_identity(
                active_user=active_user,
                active_membership=active_membership,
                activated=activated,
            )
        )
        == expected
    )


def test_provisioning_normalizes_input_and_rejects_admin_role() -> None:
    request = ProvisionMemberRequest(
        email="  NEW.STUDENT@EXAMPLE.TEST ",
        display_name="  Anna   Nová  ",
        role="STUDENT",
    )
    assert request.email == "new.student@example.test"
    assert request.display_name == "Anna Nová"
    with pytest.raises(ValidationError):
        ProvisionMemberRequest(
            email="admin@example.test",
            display_name="Eskalace",
            role="SCHOOL_ADMIN",  # type: ignore[arg-type]
        )


def test_bulk_operations_are_bounded_and_reject_duplicate_ids() -> None:
    identifier = uuid4()
    with pytest.raises(ValidationError):
        BulkMemberRequest(action="DEACTIVATE", user_ids=[identifier, identifier])
    with pytest.raises(ValidationError):
        BulkMemberRequest(action="DEACTIVATE", user_ids=[uuid4() for _ in range(51)])
    with pytest.raises(ValidationError):
        BulkClassMembersRequest(action="ADD", role="STUDENT", user_ids=[uuid4() for _ in range(51)])


def test_activation_and_password_change_enforce_password_bounds() -> None:
    with pytest.raises(ValidationError):
        ActivateMemberRequest(
            organization_slug="school",
            token="a" * 43,
            password="too-short",
        )
    with pytest.raises(ValidationError):
        ChangePasswordRequest(current_password="old", new_password="short")
