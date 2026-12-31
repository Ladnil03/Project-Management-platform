"""Shared Celery entry point for independently scaled queues."""

import asyncio
import logging
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import Settings
from app.core.deps import TenantContext
from app.core.errors import AppError, ForbiddenError
from app.db.session import create_session_factory, set_tenant_context, set_user_context
from app.events import notify
from app.modules.ai.models import BackgroundJob
from app.modules.ai.repository import AIRepository
from app.modules.ai.service import AIService
from app.modules.analytics.schemas import SimulateRequest
from app.modules.analytics.service import AnalyticsService
from app.modules.github.service import GitHubService
from app.modules.jobs import ApplyRequest
from app.modules.orgs.repository import OrgRepository
from app.modules.projects.service import ProjectService
from app.modules.scheduling.schemas import GenerateScheduleRequest
from app.modules.scheduling.service import SchedulingService
from app.worker import worker

logger = logging.getLogger(__name__)


async def perform(
    session: AsyncSession, job: BackgroundJob, settings: Settings
) -> None:
    if job.job_type == "github_event":
        job.result_payload = dict(
            await GitHubService(session, settings).sync_event(
                job.org_id, str(job.input_payload["delivery_id"])
            )
        )
        return
    await set_user_context(session, job.created_by_id)
    member = await OrgRepository(session).get_membership_by_user(
        job.org_id, job.created_by_id
    )
    if not member or not member.is_active or not job.project_id:
        raise ForbiddenError()
    tenant = TenantContext(
        job.org_id, job.created_by_id, member.id, member.role, session
    )
    await ProjectService(session)._require_project_access(
        tenant, job.project_id, require_manage=True
    )
    if job.job_type == "ai_decompose":
        await AIService(session, settings).execute_decomposition(job.org_id, job.id)
        return
    if job.job_type == "generate":
        result = await SchedulingService(session).generate(
            tenant,
            job.project_id,
            GenerateScheduleRequest.model_validate(job.input_payload),
        )
    elif job.job_type == "simulate":
        preview = await AnalyticsService(session).simulate(
            tenant, job.project_id, SimulateRequest.model_validate(job.input_payload)
        )
        job.result_payload = preview.model_dump(mode="json")
        return
    elif job.job_type == "apply":
        result = await AnalyticsService(session).apply_simulation(
            tenant, ApplyRequest.model_validate(job.input_payload).simulation_id
        )
    else:
        raise ValueError("Unknown job type")
    job.result_payload = result.model_dump(mode="json")


async def execute(
    session: AsyncSession, org_id: UUID, job_id: UUID, settings: Settings
) -> None:
    start = monotonic()
    async with session.begin():
        await set_tenant_context(session, org_id)
        repo = AIRepository(session)
        job = await repo.get_job(org_id, job_id, lock=True)
        if job is None or job.status != "queued":
            return
        try:
            async with session.begin_nested():
                await perform(session, job, settings)
        except Exception as exc:  # noqa: BLE001 - persist bounded failure state at the job boundary
            # Roll back partial domain writes but retain the failure or retry state.
            await session.refresh(job)
            job.attempts += 1
            logger.warning(
                "job=%s error=%s attempt=%d", job.id, type(exc).__name__, job.attempts
            )
            if not isinstance(exc, AppError) and job.attempts < 3:
                return
            job.status = "failed"
            job.error_message = (
                exc.message
                if isinstance(exc, AppError)
                else "Background processing failed."
            )
        else:
            if job.job_type != "ai_decompose":
                job.attempts += 1
                job.status = "completed"
        job.completed_at = datetime.now(UTC)
        logger.info(
            "job=%s type=%s status=%s duration_ms=%d",
            job.id,
            job.job_type,
            job.status,
            (monotonic() - start) * 1000,
        )


async def _run_job(org_id: UUID, job_id: UUID) -> None:
    settings = Settings()
    engine = create_async_engine(
        settings.database_url, connect_args=settings.db_connect_args
    )
    try:
        async with create_session_factory(engine)() as session:
            await execute(session, org_id, job_id, settings)
        async with Redis.from_url(settings.redis_url.get_secret_value()) as cache:
            await notify(cache, org_id)
    finally:
        await engine.dispose()


@worker.task(name="pm.execute")  # type: ignore[untyped-decorator]
def run_job(org_id_str: str, job_id_str: str) -> None:
    asyncio.run(_run_job(UUID(org_id_str), UUID(job_id_str)))
