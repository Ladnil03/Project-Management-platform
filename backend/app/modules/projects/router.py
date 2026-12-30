from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.deps import TenantContext, TenantDep, require_roles
from app.modules.projects.schemas import (
    ActivityLogResponse,
    AddProjectMemberRequest,
    CreateProjectRequest,
    ProjectListResponse,
    ProjectMemberResponse,
    ProjectResponse,
    UpdateProjectRequest,
)
from app.modules.projects.service import ProjectService

router = APIRouter(prefix="/api/v1/orgs/{org_id}/projects", tags=["projects"])

ManagerPlusDep = Annotated[
    TenantContext, Depends(require_roles("owner", "admin", "manager"))
]


@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(
    payload: CreateProjectRequest,
    tenant: ManagerPlusDep,
) -> ProjectResponse:
    return await ProjectService(tenant.session).create_project(tenant, payload)


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    tenant: TenantDep,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ProjectListResponse:
    return await ProjectService(tenant.session).list_projects(tenant, limit, offset)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    tenant: TenantDep,
) -> ProjectResponse:
    return await ProjectService(tenant.session).get_project(tenant, project_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: UUID,
    payload: UpdateProjectRequest,
    tenant: ManagerPlusDep,
) -> ProjectResponse:
    return await ProjectService(tenant.session).update_project(
        tenant, project_id, payload
    )


@router.get("/{project_id}/members", response_model=list[ProjectMemberResponse])
async def list_project_members(
    project_id: UUID,
    tenant: TenantDep,
) -> list[ProjectMemberResponse]:
    return await ProjectService(tenant.session).list_members(tenant, project_id)


@router.post(
    "/{project_id}/members", response_model=ProjectMemberResponse, status_code=201
)
async def add_project_member(
    project_id: UUID,
    payload: AddProjectMemberRequest,
    tenant: ManagerPlusDep,
) -> ProjectMemberResponse:
    return await ProjectService(tenant.session).add_member(
        tenant, project_id, payload.membership_id
    )


@router.delete("/{project_id}/members/{membership_id}", status_code=204)
async def remove_project_member(
    project_id: UUID,
    membership_id: UUID,
    tenant: ManagerPlusDep,
) -> None:
    await ProjectService(tenant.session).remove_member(
        tenant, project_id, membership_id
    )


@router.get("/{project_id}/activity", response_model=list[ActivityLogResponse])
async def list_project_activity(
    project_id: UUID,
    tenant: TenantDep,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ActivityLogResponse]:
    return await ProjectService(tenant.session).list_activity(
        tenant, project_id, limit, offset
    )
