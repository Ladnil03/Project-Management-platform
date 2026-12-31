"""Tenant-authorized scheduling commands and shared asynchronous job status."""

from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import func, select, text

from app.core.deps import TenantContext, TenantDep
from app.core.errors import ForbiddenError, NotFoundError
from app.modules.ai.models import BackgroundJob, LLMCall
from app.modules.ai.repository import AIRepository
from app.modules.ai.schemas import JobStatusResponse
from app.modules.ai.service import AIService
from app.modules.analytics.models import Simulation
from app.modules.projects.service import ProjectService

router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["jobs"])


async def enqueue(
    tenant: TenantContext, project_id: UUID, kind: str, payload: BaseModel
) -> JobStatusResponse:
    await ProjectService(tenant.session)._require_project_access(
        tenant, project_id, require_manage=True
    )
    job = await AIRepository(tenant.session).create_job(
        tenant.org_id, project_id, tenant.user_id, kind, payload.model_dump(mode="json")
    )
    return JobStatusResponse.model_validate(job)


class ApplyRequest(BaseModel):
    simulation_id: UUID


async def enqueue_apply(
    tenant: TenantContext, simulation_id: UUID
) -> JobStatusResponse:
    project_id = await tenant.session.scalar(
        select(Simulation.project_id).where(
            Simulation.org_id == tenant.org_id, Simulation.id == simulation_id
        )
    )
    if project_id is None:
        raise NotFoundError("SIMULATION_NOT_FOUND", "Simulation not found.")
    return await enqueue(
        tenant, project_id, "apply", ApplyRequest(simulation_id=simulation_id)
    )


@router.get("/jobs/{job_id}")
async def status(
    job_id: UUID, request: Request, tenant: TenantDep
) -> JobStatusResponse:
    return await AIService(tenant.session, request.app.state.settings).get_job(
        tenant, job_id
    )


@router.get("/operations/metrics")
async def metrics(tenant: TenantDep) -> dict[str, object]:
    if tenant.role not in ("owner", "admin"):
        raise ForbiddenError()
    rows = await tenant.session.execute(
        select(BackgroundJob.job_type, BackgroundJob.status, func.count())
        .where(
            BackgroundJob.org_id == tenant.org_id,
            BackgroundJob.created_at >= func.now() - text("interval '24 hours'"),
        )
        .group_by(BackgroundJob.job_type, BackgroundJob.status)
    )
    tokens = await tenant.session.scalar(
        select(func.sum(LLMCall.prompt_tokens + LLMCall.completion_tokens)).where(
            LLMCall.org_id == tenant.org_id,
            LLMCall.created_at >= func.now() - text("interval '24 hours'"),
        )
    )
    backlog = (
        await tenant.session.execute(
            text("""
        SELECT count(*),count(*) FILTER (WHERE deliveries>1),coalesce(extract(epoch from now()-min(j.created_at)),0)
        FROM job_outbox o JOIN background_jobs j ON j.id=o.job_id AND j.org_id=o.org_id
        WHERE o.org_id=:org
    """),
            {"org": tenant.org_id},
        )
    ).one()
    return {
        "jobs_24h": [
            {"kind": kind, "status": state, "count": count}
            for kind, state, count in rows
        ],
        "tokens_24h": tokens or 0,
        "pending": backlog[0],
        "redelivered_pending": backlog[1],
        "oldest_seconds": float(backlog[2]),
    }
