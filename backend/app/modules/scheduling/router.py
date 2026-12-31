from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.deps import TenantContext, TenantDep, require_roles
from app.modules.ai.schemas import JobStatusResponse
from app.modules.jobs import enqueue
from app.modules.scheduling.schemas import (
    GenerateScheduleRequest,
    ScheduleResponse,
)
from app.modules.scheduling.service import SchedulingService

router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["scheduling"])

ManagerPlusDep = Annotated[
    TenantContext, Depends(require_roles("owner", "admin", "manager"))
]


@router.post(
    "/projects/{project_id}/schedules/generate",
    response_model=JobStatusResponse,
    status_code=202,
)
async def generate_schedule(
    project_id: UUID,
    payload: GenerateScheduleRequest,
    tenant: ManagerPlusDep,
) -> JobStatusResponse:
    return await enqueue(tenant, project_id, "generate", payload)


@router.get(
    "/projects/{project_id}/schedules",
    response_model=list[ScheduleResponse],
)
async def list_schedules(
    project_id: UUID,
    tenant: TenantDep,
) -> list[ScheduleResponse]:
    return await SchedulingService(tenant.session).list_schedules(tenant, project_id)


@router.get("/schedules/{schedule_id}", response_model=ScheduleResponse)
async def get_schedule(
    schedule_id: UUID,
    tenant: TenantDep,
) -> ScheduleResponse:
    return await SchedulingService(tenant.session).get_schedule(tenant, schedule_id)


@router.post("/schedules/{schedule_id}/approve", response_model=ScheduleResponse)
async def approve_schedule(
    schedule_id: UUID,
    tenant: ManagerPlusDep,
) -> ScheduleResponse:
    return await SchedulingService(tenant.session).approve(tenant, schedule_id)
