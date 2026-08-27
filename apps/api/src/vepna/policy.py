"""Centralized authorization predicates for tenant and role boundaries."""

from collections.abc import Collection
from uuid import UUID

from vepna.auth import SessionPrincipal
from vepna.errors import ForbiddenError, NotFoundError


def require_same_organization(principal: SessionPrincipal, organization_id: UUID) -> None:
    """Conceal cross-tenant object existence as a 404 (IDOR defense)."""
    if principal.organization_id != organization_id:
        raise NotFoundError()


def require_role(principal: SessionPrincipal, allowed_roles: Collection[str]) -> None:
    """Deny by default when the session role is not explicitly listed."""
    if principal.role not in allowed_roles:
        raise ForbiddenError()


def require_user_visibility(principal: SessionPrincipal, user_id: UUID) -> None:
    """Students may inspect only their own user-scoped records."""
    if principal.role == "STUDENT" and principal.user_id != user_id:
        raise NotFoundError()
    if principal.role not in {"STUDENT", "TEACHER", "SCHOOL_ADMIN"}:
        raise ForbiddenError()
