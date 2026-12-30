from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.orgs.models import Membership
from app.modules.scheduling.models import Schedule, ScheduleEntry
from app.modules.tasks.models import Task


class SchedulingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def next_version(self, org_id: UUID, project_id: UUID) -> int:
        result = await self.session.execute(
            select(func.coalesce(func.max(Schedule.version), 0)).where(
                Schedule.org_id == org_id, Schedule.project_id == project_id
            )
        )
        return int(result.scalar_one()) + 1

    async def create_schedule(
        self,
        org_id: UUID,
        project_id: UUID,
        version: int,
        solver_status: str,
        objective_value: float,
        warnings: list[str],
        created_by_id: UUID,
    ) -> Schedule:
        schedule = Schedule(
            org_id=org_id,
            project_id=project_id,
            version=version,
            status="draft",
            solver_status=solver_status,
            objective_value=objective_value,
            warnings=warnings,
            created_by_id=created_by_id,
        )
        self.session.add(schedule)
        await self.session.flush()
        return schedule

    async def add_entries(self, entries: list[ScheduleEntry]) -> None:
        for entry in entries:
            self.session.add(entry)
        await self.session.flush()

    async def get_schedule(self, org_id: UUID, schedule_id: UUID) -> Schedule | None:
        result = await self.session.execute(
            select(Schedule).where(
                Schedule.org_id == org_id, Schedule.id == schedule_id
            )
        )
        return result.scalar_one_or_none()

    async def list_schedules(self, org_id: UUID, project_id: UUID) -> list[Schedule]:
        result = await self.session.execute(
            select(Schedule)
            .where(Schedule.org_id == org_id, Schedule.project_id == project_id)
            .order_by(Schedule.version.desc())
        )
        return list(result.scalars().all())

    async def list_entries(
        self, org_id: UUID, schedule_id: UUID
    ) -> list[tuple[ScheduleEntry, Task, User]]:
        result = await self.session.execute(
            select(ScheduleEntry, Task, User)
            .join(
                Task,
                (Task.org_id == ScheduleEntry.org_id)
                & (Task.id == ScheduleEntry.task_id),
            )
            .join(
                Membership,
                (Membership.org_id == ScheduleEntry.org_id)
                & (Membership.id == ScheduleEntry.membership_id),
            )
            .join(User, User.id == Membership.user_id)
            .where(
                ScheduleEntry.org_id == org_id,
                ScheduleEntry.schedule_id == schedule_id,
            )
            .order_by(ScheduleEntry.start_at.asc())
        )
        return list(result.tuples().all())

    async def supersede_approved(self, org_id: UUID, project_id: UUID) -> None:
        await self.session.execute(
            update(Schedule)
            .where(
                Schedule.org_id == org_id,
                Schedule.project_id == project_id,
                Schedule.status == "approved",
            )
            .values(status="superseded")
        )
