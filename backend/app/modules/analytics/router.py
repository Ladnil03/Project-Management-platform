from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.core.deps import TenantContext, TenantDep, require_roles
from app.modules.ai.schemas import JobStatusResponse
from app.modules.analytics.schemas import (
    OrgAnalyticsResponse,
    RiskAlertResponse,
    SimulateRequest,
)
from app.modules.analytics.service import AnalyticsService
from app.modules.jobs import enqueue, enqueue_apply

router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["analytics"])

ManagerPlusDep = Annotated[
    TenantContext, Depends(require_roles("owner", "admin", "manager"))
]


@router.post(
    "/projects/{project_id}/schedules/simulate",
    response_model=JobStatusResponse,
    status_code=202,
)
async def simulate_schedule(
    project_id: UUID,
    payload: SimulateRequest,
    tenant: ManagerPlusDep,
) -> JobStatusResponse:
    await AnalyticsService(tenant.session)._check_scenario(tenant, project_id, payload)
    return await enqueue(tenant, project_id, "simulate", payload)


@router.post(
    "/simulations/{simulation_id}/apply",
    response_model=JobStatusResponse,
    status_code=202,
)
async def apply_simulation(
    simulation_id: UUID,
    tenant: ManagerPlusDep,
) -> JobStatusResponse:
    return await enqueue_apply(tenant, simulation_id)


@router.post(
    "/projects/{project_id}/risks/evaluate",
    response_model=list[RiskAlertResponse],
)
async def evaluate_risks(
    project_id: UUID,
    tenant: ManagerPlusDep,
) -> list[RiskAlertResponse]:
    return await AnalyticsService(tenant.session).evaluate_risks(tenant, project_id)


@router.get(
    "/projects/{project_id}/risks",
    response_model=list[RiskAlertResponse],
)
async def list_risks(
    project_id: UUID,
    tenant: TenantDep,
) -> list[RiskAlertResponse]:
    return await AnalyticsService(tenant.session).list_risks(tenant, project_id)


@router.patch(
    "/risks/{risk_id}/acknowledge",
    response_model=RiskAlertResponse,
)
async def acknowledge_risk(
    risk_id: UUID,
    tenant: ManagerPlusDep,
) -> RiskAlertResponse:
    return await AnalyticsService(tenant.session).acknowledge_risk(tenant, risk_id)


@router.get("/analytics", response_model=OrgAnalyticsResponse)
async def get_org_analytics(
    request: Request,
    tenant: TenantDep,
) -> OrgAnalyticsResponse:
    latencies = list(getattr(request.app.state, "latencies", []))
    return await AnalyticsService(tenant.session).get_org_analytics(tenant, latencies)
