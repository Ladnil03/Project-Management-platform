from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ai.models import BackgroundJob, LLMCall
from app.modules.orgs.models import Organisation


class AIRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_quota(self, org_id: UUID) -> None:
        await self.session.execute(
            select(Organisation.id).where(Organisation.id == org_id).with_for_update()
        )

    async def count_org_jobs_last_24h(self, org_id: UUID) -> int:
        since = datetime.now(UTC) - timedelta(hours=24)
        result = await self.session.execute(
            select(func.count(BackgroundJob.id)).where(
                BackgroundJob.org_id == org_id,
                BackgroundJob.job_type == "ai_decompose",
                BackgroundJob.created_at >= since,
            )
        )
        return int(result.scalar_one())

    async def get_job_by_idempotency(
        self, org_id: UUID, idempotency_key: str
    ) -> BackgroundJob | None:
        result = await self.session.execute(
            select(BackgroundJob).where(
                BackgroundJob.org_id == org_id,
                BackgroundJob.idempotency_key == idempotency_key,
            )
        )
        return result.scalar_one_or_none()

    async def get_job(
        self, org_id: UUID, job_id: UUID, *, lock: bool = False
    ) -> BackgroundJob | None:
        stmt = select(BackgroundJob).where(
            BackgroundJob.org_id == org_id, BackgroundJob.id == job_id
        )
        if lock:
            stmt = stmt.with_for_update()
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_job(
        self,
        org_id: UUID,
        project_id: UUID | None,
        created_by_id: UUID,
        job_type: str,
        input_payload: dict[str, object],
        idempotency_key: str | None = None,
    ) -> BackgroundJob:
        job = BackgroundJob(
            org_id=org_id,
            project_id=project_id,
            created_by_id=created_by_id,
            job_type=job_type,
            status="queued",
            idempotency_key=idempotency_key,
            input_payload=input_payload,
        )
        self.session.add(job)
        await self.session.flush()
        return job

    async def record_llm_call(
        self,
        org_id: UUID,
        job_id: UUID,
        provider: str,
        model: str,
        prompt_version: str,
        status: str,
        latency_ms: int,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> LLMCall:
        call = LLMCall(
            org_id=org_id,
            job_id=job_id,
            provider=provider,
            model=model,
            prompt_version=prompt_version,
            status=status,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        self.session.add(call)
        await self.session.flush()
        return call
