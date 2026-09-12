"""Tenant-scoped organization endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from vepna.auth_deps import CurrentPrincipal
from vepna.db import db_session
from vepna.errors import NotFoundError
from vepna.models import Membership, Organization, User
from vepna.pagination import PaginationParams
from vepna.policy import require_role

router = APIRouter(prefix="/orgs", tags=["organizations"])


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    status: str


class OrganizationMemberResponse(BaseModel):
    user_id: str
    email: str
    display_name: str
    role: str


@router.get("/current", response_model=OrganizationResponse)
async def current_organization(principal: CurrentPrincipal) -> OrganizationResponse:
    async with db_session(principal.organization_id) as session:
        organization = await session.scalar(
            select(Organization).where(Organization.id == principal.organization_id)
        )
    if organization is None:
        # The membership dependency already validates this relationship. This
        # branch is defensive for a concurrent organization deletion.
        raise NotFoundError()
    return OrganizationResponse(
        id=str(organization.id),
        name=organization.name,
        slug=organization.slug,
        status=organization.status,
    )


@router.get("/current/members", response_model=list[OrganizationMemberResponse])
async def current_members(
    principal: CurrentPrincipal, pagination: PaginationParams
) -> list[OrganizationMemberResponse]:
    require_role(principal, {"SCHOOL_ADMIN"})
    async with db_session(principal.organization_id) as session:
        rows = (
            await session.execute(
                select(User, Membership)
                .join(Membership, Membership.user_id == User.id)
                .where(
                    Membership.organization_id == principal.organization_id,
                    Membership.is_active.is_(True),
                    User.is_active.is_(True),
                )
                .order_by(User.display_name, User.id)
                .limit(pagination.limit)
                .offset(pagination.offset)
            )
        ).all()
    return [
        OrganizationMemberResponse(
            user_id=str(user.id),
            email=user.email,
            display_name=user.display_name,
            role=membership.role,
        )
        for user, membership in rows
    ]
