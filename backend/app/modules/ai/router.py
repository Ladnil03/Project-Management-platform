from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.core.deps import TenantContext, TenantDep, require_roles
from app.modules.ai.schemas import (
    ApproveDraftsRequest,
    DecomposeRequest,
    JobStatusResponse,
)
from app.modules.ai.service import AIService
from app.modules.tasks.schemas import TaskResponse

router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["ai"])

ManagerPlusDep = Annotated[
    TenantContext, Depends(require_roles("owner", "admin", "manager"))
]


@router.post(
    "/projects/{project_id}/ai/decompose",
    response_model=JobStatusResponse,
    status_code=202,
)
async def enqueue_decomposition(
    project_id: UUID,
    payload: DecomposeRequest,
    request: Request,
    tenant: ManagerPlusDep,
) -> JobStatusResponse:
    return await AIService(
        tenant.session, request.app.state.settings
    ).enqueue_decomposition(tenant, project_id, payload)


@router.get("/ai/jobs/{job_id}", response_model=JobStatusResponse)
async def get_ai_job(
    job_id: UUID,
    request: Request,
    tenant: TenantDep,
) -> JobStatusResponse:
    return await AIService(tenant.session, request.app.state.settings).get_job(
        tenant, job_id
    )


@router.post(
    "/projects/{project_id}/ai/jobs/{job_id}/approve",
    response_model=list[TaskResponse],
    status_code=201,
)
async def approve_ai_drafts(
    project_id: UUID,
    job_id: UUID,
    payload: ApproveDraftsRequest,
    request: Request,
    tenant: ManagerPlusDep,
) -> list[TaskResponse]:
    return await AIService(tenant.session, request.app.state.settings).approve_drafts(
        tenant, project_id, job_id, payload
    )
