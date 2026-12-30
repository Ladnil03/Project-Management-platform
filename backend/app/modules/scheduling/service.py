from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.deps import TenantContext
from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.modules.allocation.repository import AllocationRepository
from app.modules.projects.repository import ProjectRepository
from app.modules.projects.service import ProjectService
from app.modules.scheduling.models import Schedule, ScheduleEntry
from app.modules.scheduling.repository import SchedulingRepository
from app.modules.scheduling.schemas import (
    GenerateScheduleRequest,
    ScheduleEntryResponse,
    ScheduleResponse,
)
from app.modules.scheduling.solver import (
    DeveloperCalendar,
    SchedulableTask,
    solve_project_schedule,
)
from app.modules.tasks.repository import TaskRepository


def _expand_leave(start: date, end: date) -> set[date]:
    days: set[date] = set()
    cur = start
    while cur <= end:
        days.add(cur)
        cur += timedelta(days=1)
    return days


class SchedulingService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = SchedulingRepository(session)
        self.project_service = ProjectService(session)
        self.project_repo = ProjectRepository(session)
        self.task_repo = TaskRepository(session)
        self.alloc_repo = AllocationRepository(session)

    async def _hydrate(self, org_id: UUID, schedule: Schedule) -> ScheduleResponse:
        rows = await self.repo.list_entries(org_id, schedule.id)
        return ScheduleResponse(
            id=schedule.id,
            org_id=schedule.org_id,
            project_id=schedule.project_id,
            version=schedule.version,
            status=schedule.status,
            solver_status=schedule.solver_status,
            objective_value=schedule.objective_value,
            warnings=schedule.warnings,
            created_at=schedule.created_at,
            approved_at=schedule.approved_at,
            entries=[
                ScheduleEntryResponse(
                    id=entry.id,
                    task_id=entry.task_id,
                    task_title=task.title,
                    membership_id=entry.membership_id,
                    assignee_name=user.full_name,
                    start_at=entry.start_at,
                    end_at=entry.end_at,
                    lateness_hours=entry.lateness_hours,
                )
                for entry, task, user in rows
            ],
        )

    async def generate(
        self,
        tenant: TenantContext,
        project_id: UUID,
        payload: GenerateScheduleRequest,
    ) -> ScheduleResponse:
        await self.project_service._require_project_access(
            tenant, project_id, require_manage=True
        )
        tasks, total = await self.task_repo.list_tasks(
            tenant.org_id, project_id, status=None, priority=None, limit=500, offset=0
        )
        if total > len(tasks):
            raise ValidationAppError(
                "PROJECT_TOO_LARGE", "Scheduling supports up to 500 tasks per project."
            )
        active_tasks = [t for t in tasks if t.status != "done"]
        task_ids = [t.id for t in active_tasks]
        assign_rows = await self.task_repo.list_assignments_for_tasks(
            tenant.org_id, task_ids
        )
        assignee_by_task: dict[UUID, UUID] = {}
        for assignment, _, _ in assign_rows:
            assignee_by_task.setdefault(assignment.task_id, assignment.membership_id)

        deps = await self.task_repo.list_dependencies_for_project(
            tenant.org_id, project_id
        )
        edges = [(d.predecessor_id, d.successor_id) for d in deps]

        all_leaves = await self.alloc_repo.list_leaves(tenant.org_id)
        leaves_by_member: dict[UUID, set[date]] = {}
        for lv in all_leaves:
            if lv.status == "approved":
                leaves_by_member.setdefault(lv.membership_id, set()).update(
                    _expand_leave(lv.start_date, lv.end_date)
                )

        calendars: dict[UUID, DeveloperCalendar] = {}
        for mid in set(assignee_by_task.values()):
            avail_rows = await self.alloc_repo.get_availability(tenant.org_id, mid)
            weekly = {r.weekday: r.hours_per_day for r in avail_rows}
            calendars[mid] = DeveloperCalendar(
                membership_id=mid,
                weekly_hours=weekly,
                leave_dates=leaves_by_member.get(mid, set()),
            )

        schedulable = [
            SchedulableTask(
                task_id=t.id,
                title=t.title,
                estimated_hours=t.estimated_hours,
                priority=t.priority,
                due_date=t.due_date,
                membership_id=assignee_by_task.get(t.id),
                is_pinned=t.is_pinned,
                pinned_start=t.pinned_start,
            )
            for t in active_tasks
        ]

        horizon_start = payload.horizon_start or date.today()
        result = await run_in_threadpool(
            solve_project_schedule,
            tasks=schedulable,
            edges=edges,
            calendars=calendars,
            horizon_start=horizon_start,
            horizon_days=payload.horizon_days,
            time_limit_seconds=payload.time_limit_seconds,
        )
        if result.error_message is not None and result.solver_status in (
            "INFEASIBLE",
            "MODEL_INVALID",
            "UNKNOWN",
        ):
            raise ValidationAppError(
                f"SCHEDULE_{result.solver_status}", result.error_message
            )

        await self.project_repo.lock_project(tenant.org_id, project_id)
        version = await self.repo.next_version(tenant.org_id, project_id)
        schedule = await self.repo.create_schedule(
            org_id=tenant.org_id,
            project_id=project_id,
            version=version,
            solver_status=result.solver_status,
            objective_value=result.objective_value,
            warnings=result.warnings,
            created_by_id=tenant.user_id,
        )
        entry_models = [
            ScheduleEntry(
                org_id=tenant.org_id,
                schedule_id=schedule.id,
                task_id=e.task_id,
                membership_id=e.membership_id,
                start_at=e.start_at,
                end_at=e.end_at,
                lateness_hours=e.lateness_hours,
            )
            for e in result.entries
        ]
        await self.repo.add_entries(entry_models)
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=project_id,
            actor_user_id=tenant.user_id,
            action="schedule.generated",
            entity_type="schedule",
            entity_id=schedule.id,
            details={"version": version, "solver_status": result.solver_status},
        )
        return await self._hydrate(tenant.org_id, schedule)

    async def list_schedules(
        self, tenant: TenantContext, project_id: UUID
    ) -> list[ScheduleResponse]:
        await self.project_service._require_project_access(tenant, project_id)
        schedules = await self.repo.list_schedules(tenant.org_id, project_id)
        return [await self._hydrate(tenant.org_id, s) for s in schedules]

    async def get_schedule(
        self, tenant: TenantContext, schedule_id: UUID
    ) -> ScheduleResponse:
        schedule = await self.repo.get_schedule(tenant.org_id, schedule_id)
        if schedule is None:
            raise NotFoundError("SCHEDULE_NOT_FOUND", "Schedule not found.")
        await self.project_service._require_project_access(tenant, schedule.project_id)
        return await self._hydrate(tenant.org_id, schedule)

    async def approve(
        self, tenant: TenantContext, schedule_id: UUID
    ) -> ScheduleResponse:
        schedule = await self.repo.get_schedule(tenant.org_id, schedule_id)
        if schedule is None:
            raise NotFoundError("SCHEDULE_NOT_FOUND", "Schedule not found.")
        await self.project_service._require_project_access(
            tenant, schedule.project_id, require_manage=True
        )
        await self.project_repo.lock_project(tenant.org_id, schedule.project_id)
        await self.session.refresh(schedule)
        if schedule.status != "draft":
            raise ConflictError(
                "ALREADY_APPROVED", "Only draft schedules can be approved."
            )
        await self.repo.supersede_approved(tenant.org_id, schedule.project_id)
        schedule.status = "approved"
        schedule.approved_by_id = tenant.user_id
        schedule.approved_at = datetime.now(UTC)
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=schedule.project_id,
            actor_user_id=tenant.user_id,
            action="schedule.approved",
            entity_type="schedule",
            entity_id=schedule.id,
            details={"version": schedule.version},
        )
        return await self._hydrate(tenant.org_id, schedule)
