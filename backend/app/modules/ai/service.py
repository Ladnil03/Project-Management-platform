import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.core.deps import TenantContext
from app.core.errors import AppError, ConflictError, NotFoundError, ValidationAppError
from app.modules.ai.provider import GroqProvider, LLMProvider, LLMProviderError
from app.modules.ai.repository import AIRepository
from app.modules.ai.schemas import (
    ApproveDraftsRequest,
    DecomposeRequest,
    DecompositionOutput,
    JobStatusResponse,
)
from app.modules.projects.repository import ProjectRepository
from app.modules.projects.service import ProjectService
from app.modules.tasks.models import Task
from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.schemas import TaskResponse
from app.modules.tasks.service import TaskService

PROMPT_VERSION = "decompose_v1"
_PROMPT_PATH = Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt"


def load_system_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8")


def wrap_untrusted_requirement(requirement_text: str) -> str:
    sanitized = requirement_text.replace("</UNTRUSTED_REQUIREMENT>", "")
    return (
        "Decompose the following project requirement into tasks.\n\n"
        "<UNTRUSTED_REQUIREMENT>\n"
        f"{sanitized.strip()}\n"
        "</UNTRUSTED_REQUIREMENT>"
    )


def build_provider(settings: Settings) -> LLMProvider:
    api_key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else ""
    return GroqProvider(
        api_key=api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )


class AIService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = AIRepository(session)
        self.project_service = ProjectService(session)
        self.project_repo = ProjectRepository(session)
        self.task_repo = TaskRepository(session)
        self.task_service = TaskService(session)

    async def enqueue_decomposition(
        self,
        tenant: TenantContext,
        project_id: UUID,
        payload: DecomposeRequest,
    ) -> JobStatusResponse:
        await self.project_service._require_project_access(
            tenant, project_id, require_manage=True
        )
        # Keep the quota check, idempotency lookup and insert in one critical section.
        await self.repo.lock_quota(tenant.org_id)
        if payload.idempotency_key:
            existing = await self.repo.get_job_by_idempotency(
                tenant.org_id, payload.idempotency_key
            )
            if existing is not None:
                if (
                    existing.project_id != project_id
                    or existing.input_payload.get("requirement_text")
                    != payload.requirement_text
                ):
                    raise ConflictError(
                        "IDEMPOTENCY_CONFLICT",
                        "Use a different key for a different request.",
                    )
                return JobStatusResponse.model_validate(existing)

        used_today = await self.repo.count_org_jobs_last_24h(tenant.org_id)
        if used_today >= self.settings.ai_daily_org_limit:
            raise AppError(
                429,
                "AI_QUOTA_EXCEEDED",
                f"Daily AI decomposition limit ({self.settings.ai_daily_org_limit}) reached for this organisation.",
            )

        job = await self.repo.create_job(
            org_id=tenant.org_id,
            project_id=project_id,
            created_by_id=tenant.user_id,
            job_type="ai_decompose",
            idempotency_key=payload.idempotency_key,
            input_payload={"requirement_text": payload.requirement_text},
        )
        from app.modules.ai.tasks import run_ai_decomposition

        await run_in_threadpool(
            run_ai_decomposition.apply_async,
            args=[str(tenant.org_id), str(job.id)],
            countdown=1,
        )
        return JobStatusResponse.model_validate(job)

    async def get_job(self, tenant: TenantContext, job_id: UUID) -> JobStatusResponse:
        job = await self.repo.get_job(tenant.org_id, job_id)
        if job is None:
            raise NotFoundError("JOB_NOT_FOUND", "Background job not found.")
        if job.project_id is not None:
            await self.project_service._require_project_access(tenant, job.project_id)
        return JobStatusResponse.model_validate(job)

    async def execute_decomposition(
        self,
        org_id: UUID,
        job_id: UUID,
        provider: LLMProvider | None = None,
    ) -> None:
        job = await self.repo.get_job(org_id, job_id, lock=True)
        if job is None:
            # If the worker beat the producer's commit, wait for its quota lock.
            await self.repo.lock_quota(org_id)
            job = await self.repo.get_job(org_id, job_id, lock=True)
        if job is None or job.status != "queued":
            return

        job.status = "running"
        job.attempts += 1
        await self.session.flush()

        llm = provider or build_provider(self.settings)
        system_prompt = load_system_prompt()
        requirement_text = str(job.input_payload.get("requirement_text", ""))
        user_prompt = wrap_untrusted_requirement(requirement_text)

        last_error = ""
        for attempt_idx in range(2):
            prompt_to_send = (
                user_prompt
                if attempt_idx == 0
                else (
                    f"{user_prompt}\n\n"
                    f"PREVIOUS OUTPUT FAILED VALIDATION:\n{last_error}\n"
                    "Fix the JSON structure and dependency rules, and return valid JSON only."
                )
            )
            try:
                result = await llm.generate_json(system_prompt, prompt_to_send)
            except LLMProviderError as exc:
                await self.repo.record_llm_call(
                    org_id=org_id,
                    job_id=job.id,
                    provider="groq",
                    model=self.settings.llm_model,
                    prompt_version=PROMPT_VERSION,
                    status="provider_error",
                    latency_ms=0,
                    prompt_tokens=0,
                    completion_tokens=0,
                )
                job.status = "failed"
                job.error_message = f"AI provider unavailable ({exc}). You can still create tasks manually."
                job.completed_at = datetime.now(UTC)
                return

            try:
                parsed_raw = json.loads(result.content)
                validated = DecompositionOutput.model_validate(parsed_raw)
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_error = str(exc)[:1000]
                await self.repo.record_llm_call(
                    org_id=org_id,
                    job_id=job.id,
                    provider=result.provider,
                    model=result.model,
                    prompt_version=PROMPT_VERSION,
                    status="validation_failed",
                    latency_ms=result.latency_ms,
                    prompt_tokens=result.prompt_tokens,
                    completion_tokens=result.completion_tokens,
                )
                continue

            await self.repo.record_llm_call(
                org_id=org_id,
                job_id=job.id,
                provider=result.provider,
                model=result.model,
                prompt_version=PROMPT_VERSION,
                status="success",
                latency_ms=result.latency_ms,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
            )
            job.status = "completed"
            job.result_payload = validated.model_dump(mode="json")
            job.error_message = None
            job.completed_at = datetime.now(UTC)
            return

        job.status = "failed"
        job.error_message = "AI output failed validation after retry. Please refine the requirement or create tasks manually."
        job.completed_at = datetime.now(UTC)

    async def approve_drafts(
        self,
        tenant: TenantContext,
        project_id: UUID,
        job_id: UUID,
        payload: ApproveDraftsRequest,
    ) -> list[TaskResponse]:
        await self.project_service._require_project_access(
            tenant, project_id, require_manage=True
        )
        job = await self.repo.get_job(tenant.org_id, job_id, lock=True)
        if job is None or job.project_id != project_id:
            raise NotFoundError("JOB_NOT_FOUND", "AI decomposition job not found.")
        if job.status != "completed":
            raise ValidationAppError(
                "JOB_NOT_COMPLETED", "Only completed AI jobs can be approved."
            )

        if job.result_payload and job.result_payload.get("approved_at"):
            raise ConflictError(
                "ALREADY_APPROVED", "These drafts have already been approved."
            )
        job.result_payload = {
            **(job.result_payload or {}),
            "approved_at": datetime.now(UTC).isoformat(),
        }
        temp_to_task: dict[str, Task] = {}
        created_tasks: list[Task] = []
        for idx, item in enumerate(payload.tasks):
            desc_parts = [item.description.strip()] if item.description.strip() else []
            if item.acceptance_criteria:
                desc_parts.append(
                    "Acceptance Criteria:\n"
                    + "\n".join(f"- {c}" for c in item.acceptance_criteria)
                )
            if item.required_skills:
                desc_parts.append("Required Skills: " + ", ".join(item.required_skills))
            task = await self.task_repo.create_task(
                org_id=tenant.org_id,
                project_id=project_id,
                title=item.title,
                description="\n\n".join(desc_parts),
                status="todo",
                priority=item.priority,
                estimated_hours=item.estimated_hours,
                due_date=None,
                position=idx,
                created_by_id=tenant.user_id,
            )
            temp_to_task[item.temp_id] = task
            created_tasks.append(task)

        for item in payload.tasks:
            successor = temp_to_task[item.temp_id]
            for dep_temp_id in item.dependencies:
                predecessor = temp_to_task[dep_temp_id]
                await self.task_repo.add_dependency(
                    tenant.org_id, project_id, predecessor.id, successor.id
                )

        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=project_id,
            actor_user_id=tenant.user_id,
            action="ai.drafts_approved",
            entity_type="background_job",
            entity_id=job.id,
            details={"created_count": len(created_tasks)},
        )
        return await self.task_service._hydrate_tasks(
            tenant.org_id, project_id, created_tasks
        )
