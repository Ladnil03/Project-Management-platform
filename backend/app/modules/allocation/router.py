from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.deps import TenantContext, TenantDep, require_roles
from app.modules.allocation.schemas import (
    AllocationWeightsSchema,
    AvailabilityDayItem,
    CreateLeaveRequest,
    DecideRecommendationRequest,
    LeaveResponse,
    RecommendationCandidateResponse,
    RecommendRequest,
    SetAvailabilityRequest,
    SetTaskSkillsRequest,
    SetUserSkillsRequest,
    SkillCreateRequest,
    SkillResponse,
    UpdateLeaveStatusRequest,
)
from app.modules.allocation.service import AllocationService
from app.modules.tasks.schemas import TaskResponse

router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["allocation"])

AdminOrOwnerDep = Annotated[TenantContext, Depends(require_roles("owner", "admin"))]
ManagerPlusDep = Annotated[
    TenantContext, Depends(require_roles("owner", "admin", "manager"))
]


@router.get("/skills", response_model=list[SkillResponse])
async def list_skills(tenant: TenantDep) -> list[SkillResponse]:
    return await AllocationService(tenant.session).list_skills(tenant.org_id)


@router.post("/skills", response_model=SkillResponse, status_code=201)
async def create_skill(payload: SkillCreateRequest, tenant: TenantDep) -> SkillResponse:
    return await AllocationService(tenant.session).create_skill(
        tenant.org_id, payload.name
    )


@router.get("/members/me/skills", response_model=list[SkillResponse])
async def get_my_skills(tenant: TenantDep) -> list[SkillResponse]:
    return await AllocationService(tenant.session).get_my_skills(tenant)


@router.put("/members/me/skills", response_model=list[SkillResponse])
async def set_my_skills(
    payload: SetUserSkillsRequest, tenant: TenantDep
) -> list[SkillResponse]:
    return await AllocationService(tenant.session).set_my_skills(tenant, payload.skills)


@router.put("/tasks/{task_id}/skills", response_model=list[SkillResponse])
async def set_task_skills(
    task_id: UUID, payload: SetTaskSkillsRequest, tenant: ManagerPlusDep
) -> list[SkillResponse]:
    return await AllocationService(tenant.session).set_task_skills(
        tenant, task_id, payload.skills
    )


@router.get("/members/me/availability", response_model=list[AvailabilityDayItem])
async def get_my_availability(tenant: TenantDep) -> list[AvailabilityDayItem]:
    return await AllocationService(tenant.session).get_my_availability(tenant)


@router.put("/members/me/availability", response_model=list[AvailabilityDayItem])
async def set_my_availability(
    payload: SetAvailabilityRequest, tenant: TenantDep
) -> list[AvailabilityDayItem]:
    return await AllocationService(tenant.session).set_my_availability(
        tenant, payload.days
    )


@router.get("/leaves", response_model=list[LeaveResponse])
async def list_leaves(tenant: TenantDep) -> list[LeaveResponse]:
    return await AllocationService(tenant.session).list_leaves(tenant)


@router.post("/leaves", response_model=LeaveResponse, status_code=201)
async def create_leave(payload: CreateLeaveRequest, tenant: TenantDep) -> LeaveResponse:
    return await AllocationService(tenant.session).create_leave(tenant, payload)


@router.patch("/leaves/{leave_id}", response_model=LeaveResponse)
async def update_leave_status(
    leave_id: UUID, payload: UpdateLeaveStatusRequest, tenant: ManagerPlusDep
) -> LeaveResponse:
    return await AllocationService(tenant.session).update_leave_status(
        tenant, leave_id, payload.status
    )


@router.get("/allocation/weights", response_model=AllocationWeightsSchema)
async def get_weights(tenant: TenantDep) -> AllocationWeightsSchema:
    return await AllocationService(tenant.session).get_weights(tenant.org_id)


@router.put("/allocation/weights", response_model=AllocationWeightsSchema)
async def update_weights(
    payload: AllocationWeightsSchema, tenant: AdminOrOwnerDep
) -> AllocationWeightsSchema:
    return await AllocationService(tenant.session).update_weights(
        tenant.org_id, payload
    )


@router.post(
    "/tasks/{task_id}/recommendations",
    response_model=list[RecommendationCandidateResponse],
)
async def recommend_for_task(
    task_id: UUID,
    payload: RecommendRequest,
    tenant: ManagerPlusDep,
) -> list[RecommendationCandidateResponse]:
    return await AllocationService(tenant.session).recommend_for_task(
        tenant, task_id, payload
    )


@router.post(
    "/recommendations/{recommendation_id}/decide",
    response_model=TaskResponse,
)
async def decide_recommendation(
    recommendation_id: UUID,
    payload: DecideRecommendationRequest,
    tenant: ManagerPlusDep,
) -> TaskResponse:
    return await AllocationService(tenant.session).decide_recommendation(
        tenant, recommendation_id, payload
    )
