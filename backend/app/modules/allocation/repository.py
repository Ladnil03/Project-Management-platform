from datetime import date
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.allocation.models import (
    AllocationWeights,
    Availability,
    Leave,
    Recommendation,
    RecommendationDecision,
    Skill,
    TaskSkill,
    UserSkill,
)
from app.modules.auth.models import User
from app.modules.orgs.models import Membership
from app.modules.projects.models import ProjectMember
from app.modules.tasks.models import Assignment, Task


class AllocationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_skills(self, org_id: UUID) -> list[Skill]:
        result = await self.session.execute(
            select(Skill).where(Skill.org_id == org_id).order_by(Skill.name.asc())
        )
        return list(result.scalars().all())

    async def get_or_create_skill(
        self, org_id: UUID, name: str, embedding: list[float] | None
    ) -> Skill:
        norm = name.strip().lower()
        result = await self.session.execute(
            select(Skill).where(Skill.org_id == org_id, Skill.name == norm)
        )
        existing = result.scalar_one_or_none()
        if existing is not None:
            if existing.embedding is None and embedding is not None:
                existing.embedding = embedding
            return existing
        skill = Skill(org_id=org_id, name=norm, embedding=embedding)
        self.session.add(skill)
        await self.session.flush()
        return skill

    async def replace_user_skills(
        self, org_id: UUID, membership_id: UUID, skill_ids: list[UUID]
    ) -> None:
        await self.session.execute(
            delete(UserSkill).where(
                UserSkill.org_id == org_id,
                UserSkill.membership_id == membership_id,
            )
        )
        for sid in skill_ids:
            self.session.add(
                UserSkill(org_id=org_id, membership_id=membership_id, skill_id=sid)
            )

    async def get_user_skills(self, org_id: UUID, membership_id: UUID) -> list[Skill]:
        result = await self.session.execute(
            select(Skill)
            .join(UserSkill, UserSkill.skill_id == Skill.id)
            .where(
                UserSkill.org_id == org_id,
                UserSkill.membership_id == membership_id,
            )
            .order_by(Skill.name.asc())
        )
        return list(result.scalars().all())

    async def replace_task_skills(
        self, org_id: UUID, task_id: UUID, skill_ids: list[UUID]
    ) -> None:
        await self.session.execute(
            delete(TaskSkill).where(
                TaskSkill.org_id == org_id, TaskSkill.task_id == task_id
            )
        )
        for sid in skill_ids:
            self.session.add(TaskSkill(org_id=org_id, task_id=task_id, skill_id=sid))

    async def get_task_skills(self, org_id: UUID, task_id: UUID) -> list[Skill]:
        result = await self.session.execute(
            select(Skill)
            .join(TaskSkill, TaskSkill.skill_id == Skill.id)
            .where(TaskSkill.org_id == org_id, TaskSkill.task_id == task_id)
            .order_by(Skill.name.asc())
        )
        return list(result.scalars().all())

    async def get_availability(
        self, org_id: UUID, membership_id: UUID
    ) -> list[Availability]:
        result = await self.session.execute(
            select(Availability)
            .where(
                Availability.org_id == org_id,
                Availability.membership_id == membership_id,
            )
            .order_by(Availability.weekday.asc())
        )
        return list(result.scalars().all())

    async def upsert_availability(
        self, org_id: UUID, membership_id: UUID, days: list[tuple[int, float]]
    ) -> list[Availability]:
        await self.session.execute(
            delete(Availability).where(
                Availability.org_id == org_id,
                Availability.membership_id == membership_id,
            )
        )
        rows = []
        for weekday, hours in days:
            row = Availability(
                org_id=org_id,
                membership_id=membership_id,
                weekday=weekday,
                hours_per_day=hours,
            )
            self.session.add(row)
            rows.append(row)
        await self.session.flush()
        return rows

    async def create_leave(
        self,
        org_id: UUID,
        membership_id: UUID,
        start_date: date,
        end_date: date,
        reason: str,
        status: str = "approved",
    ) -> Leave:
        leave = Leave(
            org_id=org_id,
            membership_id=membership_id,
            start_date=start_date,
            end_date=end_date,
            reason=reason.strip(),
            status=status,
        )
        self.session.add(leave)
        await self.session.flush()
        return leave

    async def list_leaves(self, org_id: UUID) -> list[Leave]:
        result = await self.session.execute(
            select(Leave)
            .where(Leave.org_id == org_id)
            .order_by(Leave.start_date.desc())
        )
        return list(result.scalars().all())

    async def get_leave(self, org_id: UUID, leave_id: UUID) -> Leave | None:
        result = await self.session.execute(
            select(Leave).where(Leave.org_id == org_id, Leave.id == leave_id)
        )
        return result.scalar_one_or_none()

    async def get_weights(self, org_id: UUID) -> AllocationWeights | None:
        result = await self.session.execute(
            select(AllocationWeights).where(AllocationWeights.org_id == org_id)
        )
        return result.scalar_one_or_none()

    async def upsert_weights(
        self,
        org_id: UUID,
        w_skill: float,
        w_availability: float,
        w_performance: float,
        w_priority: float,
    ) -> AllocationWeights:
        row = await self.get_weights(org_id)
        if row is None:
            row = AllocationWeights(
                org_id=org_id,
                w_skill=w_skill,
                w_availability=w_availability,
                w_performance=w_performance,
                w_priority=w_priority,
            )
            self.session.add(row)
        else:
            row.w_skill = w_skill
            row.w_availability = w_availability
            row.w_performance = w_performance
            row.w_priority = w_priority
        await self.session.flush()
        return row

    async def list_eligible_members(
        self, org_id: UUID, project_id: UUID, private_only: bool
    ) -> list[tuple[Membership, User]]:
        stmt = (
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.org_id == org_id, Membership.is_active.is_(True))
        )
        if private_only:
            stmt = stmt.join(
                ProjectMember,
                (ProjectMember.org_id == Membership.org_id)
                & (ProjectMember.membership_id == Membership.id)
                & (ProjectMember.project_id == project_id),
            )
        result = await self.session.execute(stmt)
        return list(result.tuples().all())

    async def list_open_assigned_hours(
        self, org_id: UUID, membership_ids: list[UUID], exclude_task_id: UUID
    ) -> dict[UUID, float]:
        if not membership_ids:
            return {}
        result = await self.session.execute(
            select(Assignment.membership_id, Task.estimated_hours)
            .join(
                Task,
                (Task.org_id == Assignment.org_id) & (Task.id == Assignment.task_id),
            )
            .where(
                Assignment.org_id == org_id,
                Assignment.membership_id.in_(membership_ids),
                Task.id != exclude_task_id,
                Task.status != "done",
            )
        )
        totals: dict[UUID, float] = {mid: 0.0 for mid in membership_ids}
        for mid, hours in result.tuples().all():
            totals[mid] = totals.get(mid, 0.0) + float(hours)
        return totals

    async def candidate_data(
        self, org_id: UUID, membership_ids: list[UUID], completed_ids: set[UUID]
    ) -> tuple[
        dict[UUID, list[Skill]], dict[UUID, dict[int, float]], dict[UUID, set[str]]
    ]:
        skills: dict[UUID, list[Skill]] = {}
        hours: dict[UUID, dict[int, float]] = {}
        history: dict[UUID, set[str]] = {}
        if not membership_ids:
            return skills, hours, history
        skill_rows = await self.session.execute(
            select(UserSkill.membership_id, Skill)
            .join(Skill, Skill.id == UserSkill.skill_id)
            .where(
                UserSkill.org_id == org_id,
                Skill.org_id == org_id,
                UserSkill.membership_id.in_(membership_ids),
            )
        )
        for mid, skill in skill_rows.tuples():
            skills.setdefault(mid, []).append(skill)
        availability = await self.session.scalars(
            select(Availability).where(
                Availability.org_id == org_id,
                Availability.membership_id.in_(membership_ids),
            )
        )
        for row in availability:
            hours.setdefault(row.membership_id, {})[row.weekday] = row.hours_per_day

        # Keep each query below the driver's bind parameter limit.
        ids = list(completed_ids)
        for start in range(0, len(ids), 10000):
            completed = await self.session.execute(
                select(TaskSkill.task_id, Skill.name)
                .join(Skill, Skill.id == TaskSkill.skill_id)
                .where(
                    TaskSkill.org_id == org_id,
                    Skill.org_id == org_id,
                    TaskSkill.task_id.in_(ids[start : start + 10000]),
                )
            )
            for task_id, name in completed.tuples():
                history.setdefault(task_id, set()).add(name)
        return skills, hours, history

    async def list_completed_history(
        self, org_id: UUID, membership_ids: list[UUID]
    ) -> dict[UUID, list[tuple[UUID, float, float]]]:
        if not membership_ids:
            return {}
        result = await self.session.execute(
            select(
                Assignment.membership_id,
                Task.id,
                Task.estimated_hours,
                Task.actual_hours,
            )
            .join(
                Task,
                (Task.org_id == Assignment.org_id) & (Task.id == Assignment.task_id),
            )
            .where(
                Assignment.org_id == org_id,
                Assignment.membership_id.in_(membership_ids),
                Task.status == "done",
                Task.actual_hours.is_not(None),
            )
        )
        history: dict[UUID, list[tuple[UUID, float, float]]] = {
            mid: [] for mid in membership_ids
        }
        for mid, tid, est, act in result.tuples().all():
            if act is not None:
                history[mid].append((tid, float(est), float(act)))
        return history

    async def save_recommendations(
        self,
        org_id: UUID,
        task_id: UUID,
        items: list[Recommendation],
    ) -> list[Recommendation]:
        for item in items:
            self.session.add(item)
        await self.session.flush()
        return items

    async def get_recommendation(
        self, org_id: UUID, recommendation_id: UUID
    ) -> Recommendation | None:
        result = await self.session.execute(
            select(Recommendation).where(
                Recommendation.org_id == org_id,
                Recommendation.id == recommendation_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_decision_for_recommendation(
        self, org_id: UUID, recommendation_id: UUID
    ) -> RecommendationDecision | None:
        result = await self.session.execute(
            select(RecommendationDecision).where(
                RecommendationDecision.org_id == org_id,
                RecommendationDecision.recommendation_id == recommendation_id,
            )
        )
        return result.scalar_one_or_none()
