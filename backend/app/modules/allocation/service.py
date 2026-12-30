from datetime import date, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.deps import TenantContext
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.allocation.embeddings import (
    EmbeddingProvider,
    configured_embedder,
    is_legacy_embedding,
)
from app.modules.allocation.models import Recommendation, RecommendationDecision, Skill
from app.modules.allocation.repository import AllocationRepository
from app.modules.allocation.schemas import (
    AllocationWeightsSchema,
    AvailabilityDayItem,
    CreateLeaveRequest,
    DecideRecommendationRequest,
    LeaveResponse,
    RecommendationCandidateResponse,
    RecommendRequest,
    SkillResponse,
)
from app.modules.allocation.scorer import (
    CandidateInput,
    HistoricalTaskSample,
    ScoringWeights,
    TaskScoringInput,
    compute_window_capacity,
    score_candidates,
)
from app.modules.projects.repository import ProjectRepository
from app.modules.projects.service import ProjectService
from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.schemas import TaskResponse
from app.modules.tasks.service import TaskService


def _expand_leave_dates(start_date: date, end_date: date) -> set[date]:
    days: set[date] = set()
    cur = start_date
    while cur <= end_date:
        days.add(cur)
        cur += timedelta(days=1)
    return days


class AllocationService:
    def __init__(
        self,
        session: AsyncSession,
        embedder: EmbeddingProvider | None = None,
    ) -> None:
        self.session = session
        self.repo = AllocationRepository(session)
        self.project_service = ProjectService(session)
        self.project_repo = ProjectRepository(session)
        self.task_repo = TaskRepository(session)
        self.task_service = TaskService(session)
        self.embedder = embedder or configured_embedder()

    async def _embed(self, name: str) -> list[float] | None:
        if self.embedder is None:
            return None
        return await run_in_threadpool(self.embedder.embed, name.strip().lower())

    async def _vectors(self, skills: list[Skill]) -> list[list[float]]:
        if self.embedder is None:
            return []
        vectors = []
        for skill in skills:
            # Refresh legacy deterministic vectors before using them for ranking.
            if skill.embedding is None or is_legacy_embedding(skill.embedding):
                skill.embedding = await self._embed(skill.name)
            if skill.embedding is not None:
                vectors.append([float(v) for v in skill.embedding])
        return vectors

    async def list_skills(self, org_id: UUID) -> list[SkillResponse]:
        rows = await self.repo.list_skills(org_id)
        return [SkillResponse.model_validate(s) for s in rows]

    async def create_skill(self, org_id: UUID, name: str) -> SkillResponse:
        vec = await self._embed(name)
        skill = await self.repo.get_or_create_skill(org_id, name, vec)
        return SkillResponse.model_validate(skill)

    async def set_my_skills(
        self, tenant: TenantContext, skill_names: list[str]
    ) -> list[SkillResponse]:
        skills = []
        for raw in dict.fromkeys(name.strip().lower() for name in skill_names):
            if raw.strip():
                vec = await self._embed(raw)
                skills.append(
                    await self.repo.get_or_create_skill(tenant.org_id, raw, vec)
                )
        await self.repo.replace_user_skills(
            tenant.org_id, tenant.membership_id, [s.id for s in skills]
        )
        return [SkillResponse.model_validate(s) for s in skills]

    async def get_my_skills(self, tenant: TenantContext) -> list[SkillResponse]:
        rows = await self.repo.get_user_skills(tenant.org_id, tenant.membership_id)
        return [SkillResponse.model_validate(s) for s in rows]

    async def set_task_skills(
        self, tenant: TenantContext, task_id: UUID, skill_names: list[str]
    ) -> list[SkillResponse]:
        task = await self.task_repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        await self.project_service._require_project_access(
            tenant, task.project_id, require_manage=True
        )
        skills = []
        for raw in dict.fromkeys(name.strip().lower() for name in skill_names):
            if raw.strip():
                vec = await self._embed(raw)
                skills.append(
                    await self.repo.get_or_create_skill(tenant.org_id, raw, vec)
                )
        await self.repo.replace_task_skills(
            tenant.org_id, task.id, [s.id for s in skills]
        )
        return [SkillResponse.model_validate(s) for s in skills]

    async def get_my_availability(
        self, tenant: TenantContext
    ) -> list[AvailabilityDayItem]:
        rows = await self.repo.get_availability(tenant.org_id, tenant.membership_id)
        if not rows:
            return [
                AvailabilityDayItem(weekday=d, hours_per_day=8.0 if d < 5 else 0.0)
                for d in range(7)
            ]
        return [
            AvailabilityDayItem(weekday=r.weekday, hours_per_day=r.hours_per_day)
            for r in rows
        ]

    async def set_my_availability(
        self, tenant: TenantContext, days: list[AvailabilityDayItem]
    ) -> list[AvailabilityDayItem]:
        rows = await self.repo.upsert_availability(
            tenant.org_id,
            tenant.membership_id,
            [(d.weekday, d.hours_per_day) for d in days],
        )
        return [
            AvailabilityDayItem(weekday=r.weekday, hours_per_day=r.hours_per_day)
            for r in rows
        ]

    async def create_leave(
        self, tenant: TenantContext, payload: CreateLeaveRequest
    ) -> LeaveResponse:
        status = (
            "approved" if tenant.role in ("owner", "admin", "manager") else "pending"
        )
        leave = await self.repo.create_leave(
            tenant.org_id,
            tenant.membership_id,
            payload.start_date,
            payload.end_date,
            payload.reason,
            status=status,
        )
        return LeaveResponse.model_validate(leave)

    async def list_leaves(self, tenant: TenantContext) -> list[LeaveResponse]:
        rows = await self.repo.list_leaves(tenant.org_id)
        if tenant.role == "member":
            rows = [r for r in rows if r.membership_id == tenant.membership_id]
        return [LeaveResponse.model_validate(r) for r in rows]

    async def update_leave_status(
        self, tenant: TenantContext, leave_id: UUID, status: str
    ) -> LeaveResponse:
        if tenant.role not in ("owner", "admin", "manager"):
            raise ForbiddenError()
        leave = await self.repo.get_leave(tenant.org_id, leave_id)
        if leave is None:
            raise NotFoundError("LEAVE_NOT_FOUND", "Leave request not found.")
        leave.status = status
        return LeaveResponse.model_validate(leave)

    async def get_weights(self, org_id: UUID) -> AllocationWeightsSchema:
        row = await self.repo.get_weights(org_id)
        if row is None:
            return AllocationWeightsSchema(
                w_skill=0.40, w_availability=0.30, w_performance=0.20, w_priority=0.10
            )
        return AllocationWeightsSchema(
            w_skill=row.w_skill,
            w_availability=row.w_availability,
            w_performance=row.w_performance,
            w_priority=row.w_priority,
        )

    async def update_weights(
        self, org_id: UUID, payload: AllocationWeightsSchema
    ) -> AllocationWeightsSchema:
        row = await self.repo.upsert_weights(
            org_id,
            payload.w_skill,
            payload.w_availability,
            payload.w_performance,
            payload.w_priority,
        )
        return AllocationWeightsSchema(
            w_skill=row.w_skill,
            w_availability=row.w_availability,
            w_performance=row.w_performance,
            w_priority=row.w_priority,
        )

    async def _build_candidate_inputs(
        self,
        org_id: UUID,
        project_id: UUID,
        private_only: bool,
        task_id: UUID,
    ) -> list[CandidateInput]:
        members = await self.repo.list_eligible_members(
            org_id, project_id, private_only
        )
        mids = [m.id for m, _ in members]
        booked = await self.repo.list_open_assigned_hours(org_id, mids, task_id)
        raw_history = await self.repo.list_completed_history(org_id, mids)
        all_leaves = await self.repo.list_leaves(org_id)

        leaves_by_member: dict[UUID, set[date]] = {mid: set() for mid in mids}
        for lv in all_leaves:
            if lv.status == "approved" and lv.membership_id in leaves_by_member:
                leaves_by_member[lv.membership_id] |= _expand_leave_dates(
                    lv.start_date, lv.end_date
                )

        member_skills, member_hours, history_skills = await self.repo.candidate_data(
            org_id, mids, {tid for rows in raw_history.values() for tid, _, _ in rows}
        )
        inputs: list[CandidateInput] = []
        for m, u in members:
            u_skills = member_skills.get(m.id, [])
            weekly = member_hours.get(m.id, {})

            hist_samples: list[HistoricalTaskSample] = []
            for hist_tid, est, act in raw_history.get(m.id, []):
                hist_samples.append(
                    HistoricalTaskSample(
                        estimated_hours=est,
                        actual_hours=act,
                        skill_names=history_skills.get(hist_tid, set()),
                    )
                )

            inputs.append(
                CandidateInput(
                    membership_id=m.id,
                    full_name=u.full_name,
                    email=u.email,
                    skills={s.name for s in u_skills},
                    skill_embeddings=await self._vectors(u_skills),
                    weekly_hours=weekly,
                    leave_dates=leaves_by_member.get(m.id, set()),
                    assigned_hours_in_window=booked.get(m.id, 0.0),
                    history=hist_samples,
                )
            )
        return inputs

    async def recommend_for_task(
        self,
        tenant: TenantContext,
        task_id: UUID,
        payload: RecommendRequest,
    ) -> list[RecommendationCandidateResponse]:
        task = await self.task_repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        project = await self.project_service._require_project_access(
            tenant, task.project_id, require_manage=True
        )

        win_start = payload.window_start or date.today()
        if win_start > date.max - timedelta(days=7):
            raise ValidationAppError("INVALID_WINDOW", "Start date is out of range.")
        win_end = payload.window_end or (
            task.due_date
            if task.due_date and task.due_date >= win_start
            else win_start + timedelta(days=6)
        )
        if not 0 <= (win_end - win_start).days <= 365 or win_end == date.max:
            raise ValidationAppError(
                "INVALID_WINDOW", "Choose a window of up to 366 days."
            )

        task_skills = await self.repo.get_task_skills(tenant.org_id, task.id)
        weights_schema = await self.get_weights(tenant.org_id)
        weights = ScoringWeights(
            skill=weights_schema.w_skill,
            availability=weights_schema.w_availability,
            performance=weights_schema.w_performance,
            priority=weights_schema.w_priority,
        )

        candidates = await self._build_candidate_inputs(
            tenant.org_id, project.id, project.visibility == "private", task.id
        )
        scored = score_candidates(
            TaskScoringInput(
                task_id=task.id,
                estimated_hours=task.estimated_hours,
                priority=task.priority,
                required_skills={s.name for s in task_skills},
                task_skill_embeddings=await self._vectors(task_skills),
                window_start=win_start,
                window_end=win_end,
            ),
            candidates,
            weights,
            top_k=3,
        )

        rec_models: list[Recommendation] = []
        for idx, cand in enumerate(scored, start=1):
            rec_models.append(
                Recommendation(
                    org_id=tenant.org_id,
                    task_id=task.id,
                    membership_id=cand.membership_id,
                    rank=idx,
                    total_score=cand.total_score,
                    breakdown={
                        "skill_match": cand.skill_match,
                        "availability": cand.availability,
                        "past_performance": cand.past_performance,
                        "priority_fit": cand.priority_fit,
                        "matched_skills": cand.matched_skills,
                        "missing_skills": cand.missing_skills,
                        "available_hours": cand.available_hours,
                        "earliest_start": (
                            cand.earliest_start.isoformat()
                            if cand.earliest_start
                            else None
                        ),
                    },
                    explanation=cand.explanation,
                    warnings=cand.warnings,
                )
            )
        await self.repo.save_recommendations(tenant.org_id, task.id, rec_models)

        return [
            RecommendationCandidateResponse(
                id=model.id,
                task_id=model.task_id,
                membership_id=model.membership_id,
                full_name=cand.full_name,
                email=cand.email,
                rank=model.rank,
                total_score=model.total_score,
                breakdown=model.breakdown,
                explanation=model.explanation,
                warnings=model.warnings,
            )
            for model, cand in zip(rec_models, scored, strict=True)
        ]

    async def decide_recommendation(
        self,
        tenant: TenantContext,
        recommendation_id: UUID,
        payload: DecideRecommendationRequest,
    ) -> TaskResponse:
        rec = await self.repo.get_recommendation(tenant.org_id, recommendation_id)
        if rec is None:
            raise NotFoundError("RECOMMENDATION_NOT_FOUND", "Recommendation not found.")
        task = await self.task_repo.get_task(tenant.org_id, rec.task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        project = await self.project_service._require_project_access(
            tenant, task.project_id, require_manage=True
        )
        existing_dec = await self.repo.get_decision_for_recommendation(
            tenant.org_id, rec.id
        )
        if existing_dec is not None:
            raise ConflictError("ALREADY_DECIDED", "Recommendation already decided.")

        chosen_mid = (
            rec.membership_id
            if payload.decision == "accepted"
            else payload.chosen_membership_id
        )
        if chosen_mid is None:
            raise ValidationAppError(
                "MISSING_CANDIDATE", "chosen_membership_id is required when overriding."
            )

        # Revalidate eligibility and current availability before confirming assignment
        win_start = payload.window_start or date.today()
        if win_start > date.max - timedelta(days=7):
            raise ValidationAppError("INVALID_WINDOW", "Start date is out of range.")
        win_end = payload.window_end or (
            task.due_date
            if task.due_date and task.due_date >= win_start
            else win_start + timedelta(days=6)
        )
        if not 0 <= (win_end - win_start).days <= 365 or win_end == date.max:
            raise ValidationAppError(
                "INVALID_WINDOW", "Choose a window of up to 366 days."
            )
        candidates = await self._build_candidate_inputs(
            tenant.org_id, project.id, project.visibility == "private", task.id
        )
        match = next((c for c in candidates if c.membership_id == chosen_mid), None)
        if match is None:
            raise ValidationAppError(
                "INELIGIBLE_CANDIDATE", "Selected member is not eligible."
            )
        _, free_hours, _, on_full_leave = compute_window_capacity(
            match.weekly_hours,
            match.leave_dates,
            match.assigned_hours_in_window,
            win_start,
            win_end,
        )
        if on_full_leave:
            raise ConflictError(
                "STALE_RECOMMENDATION",
                "Developer is now on leave for the entire task window.",
            )
        if payload.decision == "accepted":
            prev_avail = float(rec.breakdown.get("available_hours", 0.0))  # type: ignore[arg-type]
            if prev_avail >= task.estimated_hours and free_hours < task.estimated_hours:
                raise ConflictError(
                    "STALE_RECOMMENDATION",
                    "Developer availability changed since recommendation was generated.",
                )

        self.session.add(
            RecommendationDecision(
                org_id=tenant.org_id,
                recommendation_id=rec.id,
                chosen_membership_id=chosen_mid,
                decided_by_id=tenant.user_id,
                decision=payload.decision,
                reason=payload.reason.strip(),
            )
        )
        existing_assign = await self.task_repo.get_assignment(
            tenant.org_id, task.id, chosen_mid
        )
        if existing_assign is None:
            await self.task_repo.add_assignment(
                tenant.org_id,
                task.project_id,
                task.id,
                chosen_mid,
                tenant.user_id,
            )
            # Update assignment source to reflect AI acceptance/override
            created_assign = await self.task_repo.get_assignment(
                tenant.org_id, task.id, chosen_mid
            )
            if created_assign is not None:
                created_assign.source = (
                    "ai_accepted" if payload.decision == "accepted" else "ai_overridden"
                )
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=task.project_id,
            actor_user_id=tenant.user_id,
            action=f"allocation.{payload.decision}",
            entity_type="task",
            entity_id=task.id,
            details={"membership_id": str(chosen_mid), "reason": payload.reason},
        )
        return (
            await self.task_service._hydrate_tasks(
                tenant.org_id, task.project_id, [task]
            )
        )[0]
