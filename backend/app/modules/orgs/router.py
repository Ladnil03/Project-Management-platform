from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.deps import (
    CurrentUserDep,
    SessionDep,
    TenantContext,
    TenantDep,
    require_roles,
)
from app.modules.orgs.schemas import (
    AcceptInvitationRequest,
    CreateInvitationRequest,
    CreateOrgRequest,
    InvitationResponse,
    MemberResponse,
    OrgResponse,
    UpdateMemberRequest,
)
from app.modules.orgs.service import OrgService

router = APIRouter(prefix="/api/v1", tags=["orgs"])

AdminOrOwnerDep = Annotated[TenantContext, Depends(require_roles("owner", "admin"))]


@router.post("/orgs", response_model=OrgResponse, status_code=201)
async def create_org(
    payload: CreateOrgRequest,
    user_id: CurrentUserDep,
    session: SessionDep,
) -> OrgResponse:
    return await OrgService(session).create_org(user_id, payload)


@router.get("/orgs", response_model=list[OrgResponse])
async def list_orgs(
    user_id: CurrentUserDep,
    session: SessionDep,
) -> list[OrgResponse]:
    return await OrgService(session).list_user_orgs(user_id)


@router.get("/orgs/{org_id}/members", response_model=list[MemberResponse])
async def list_members(tenant: TenantDep) -> list[MemberResponse]:
    return await OrgService(tenant.session).list_members(tenant.org_id)


@router.post(
    "/orgs/{org_id}/invitations",
    response_model=InvitationResponse,
    status_code=201,
)
async def create_invitation(
    payload: CreateInvitationRequest,
    tenant: AdminOrOwnerDep,
) -> InvitationResponse:
    return await OrgService(tenant.session).create_invitation(
        tenant.org_id, tenant.user_id, tenant.role, payload
    )


@router.post("/invitations/accept", response_model=OrgResponse)
async def accept_invitation(
    payload: AcceptInvitationRequest,
    user_id: CurrentUserDep,
    session: SessionDep,
) -> OrgResponse:
    return await OrgService(session).accept_invitation(user_id, payload.token)


@router.patch(
    "/orgs/{org_id}/members/{membership_id}",
    response_model=MemberResponse,
)
async def update_member(
    membership_id: UUID,
    payload: UpdateMemberRequest,
    tenant: AdminOrOwnerDep,
) -> MemberResponse:
    return await OrgService(tenant.session).update_member(
        tenant.org_id, tenant.user_id, tenant.role, membership_id, payload
    )
