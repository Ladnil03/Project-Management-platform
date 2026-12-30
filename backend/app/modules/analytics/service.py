from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.deps import TenantContext
from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.modules.allocation.models import RecommendationDecision
from app.modules.allocation.repository import AllocationRepository
from app.modules.analytics.models import RiskAlert, Simulation
from app.modules.analytics.schemas import (
    OrgAnalyticsResponse,
    RiskAlertResponse,
    SimulateRequest,
    SimulationResponse,
)
from app.modules.projects.repository import ProjectRepository
from app.modules.projects.service import ProjectService
from app.modules.scheduling.models import ScheduleEntry
from app.modules.scheduling.repository import SchedulingRepository
from app.modules.scheduling.schemas import ScheduleResponse
from app.modules.scheduling.service import SchedulingService
from app.modules.scheduling.solver import (
    DeveloperCalendar,
    SchedulableTask,
    SolveResult,
    solve_project_schedule,
)
from app.modules.tasks.models import Task
from app.modules.tasks.repository import TaskRepository


def _expand_leave(start: date, end: date) -> set[date]:
    days: set[date] = set()
    cur = start
    while cur <= end:
        days.add(cur)
        cur += timedelta(days=1)
    return days


def _summarize_solve(res: SolveResult) -> dict[str, object]:
    total_late = sum(e.lateness_hours for e in res.entries)
    max_end = max((e.end_at.isoformat() for e in res.entries), default=None)
    return {
        "solver_status": res.solver_status,
        "scheduled_count": len(res.entries),
        "total_lateness_hours": total_late,
        "projected_finish_at": max_end,
        "error_message": res.error_message,
    }


class AnalyticsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.project_service = ProjectService(session)
        self.project_repo = ProjectRepository(session)
        self.task_repo = TaskRepository(session)
        self.alloc_repo = AllocationRepository(session)
        self.sched_repo = SchedulingRepository(session)

    async def _check_scenario(
        self, tenant: TenantContext, project_id: UUID, payload: SimulateRequest
    ) -> None:
        project = await self.project_service._require_project_access(
            tenant, project_id, require_manage=True
        )
        if payload.scenario_type == "estimate_override":
            task = (
                await self.task_repo.get_task(tenant.org_id, payload.task_id)
                if payload.task_id
                else None
            )
            if task is None or task.project_id != project.id or task.status == "done":
                raise ValidationAppError(
                    "INVALID_SCENARIO", "Select an active task in this project."
                )
        else:
            mid = payload.membership_id
            member = (
                await self.project_service.org_repo.get_membership(tenant.org_id, mid)
                if mid
                else None
            )
            if member is None or not member.is_active:
                raise ValidationAppError(
                    "INVALID_SCENARIO", "Select an active organisation member."
                )
            if (
                project.visibility == "private"
                and member.role not in ("owner", "admin")
                and not await self.project_repo.is_project_member(
                    tenant.org_id, project_id, member.id
                )
            ):
                raise ValidationAppError(
                    "INVALID_SCENARIO", "Select a member of this project."
                )

    async def simulate(
        self,
        tenant: TenantContext,
        project_id: UUID,
        payload: SimulateRequest,
    ) -> SimulationResponse:
        await self._check_scenario(tenant, project_id, payload)
        tasks, total = await self.task_repo.list_tasks(
            tenant.org_id, project_id, status=None, priority=None, limit=500, offset=0
        )
        if total > len(tasks):
            raise ValidationAppError(
                "PROJECT_TOO_LARGE", "Simulation supports up to 500 tasks per project."
            )
        active_tasks = [t for t in tasks if t.status != "done"]
        assign_rows = await self.task_repo.list_assignments_for_tasks(
            tenant.org_id, [t.id for t in active_tasks]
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
            calendars[mid] = DeveloperCalendar(
                membership_id=mid,
                weekly_hours={r.weekday: r.hours_per_day for r in avail_rows},
                leave_dates=set(leaves_by_member.get(mid, set())),
            )

        base_tasks = [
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
        before_res = await run_in_threadpool(
            solve_project_schedule,
            base_tasks,
            edges,
            calendars,
            horizon_start=horizon_start,
        )

        # Clone & apply what-if scenario in memory only
        sim_tasks = [
            SchedulableTask(
                task_id=t.task_id,
                title=t.title,
                estimated_hours=t.estimated_hours,
                priority=t.priority,
                due_date=t.due_date,
                membership_id=t.membership_id,
                is_pinned=t.is_pinned,
                pinned_start=t.pinned_start,
            )
            for t in base_tasks
        ]
        sim_cals = {
            mid: DeveloperCalendar(
                membership_id=cal.membership_id,
                weekly_hours=dict(cal.weekly_hours),
                leave_dates=set(cal.leave_dates),
            )
            for mid, cal in calendars.items()
        }

        if payload.scenario_type == "extra_leave":
            if (
                payload.membership_id is None
                or payload.leave_start is None
                or payload.leave_end is None
            ):
                raise ValidationAppError(
                    "INVALID_SCENARIO",
                    "membership_id, leave_start, and leave_end are required.",
                )
            if payload.membership_id in sim_cals:
                sim_cals[payload.membership_id].leave_dates |= _expand_leave(
                    payload.leave_start, payload.leave_end
                )
        elif payload.scenario_type == "unavailable_member":
            if payload.membership_id is None:
                raise ValidationAppError(
                    "INVALID_SCENARIO", "membership_id is required."
                )
            for st in sim_tasks:
                if st.membership_id == payload.membership_id:
                    st.membership_id = None
        elif payload.scenario_type == "estimate_override":
            if payload.task_id is None or payload.new_estimated_hours is None:
                raise ValidationAppError(
                    "INVALID_SCENARIO", "task_id and new_estimated_hours are required."
                )
            for st in sim_tasks:
                if st.task_id == payload.task_id:
                    st.estimated_hours = payload.new_estimated_hours
        elif payload.scenario_type == "new_urgent_task":
            if (
                payload.new_task_title is None
                or payload.new_task_hours is None
                or payload.membership_id is None
            ):
                raise ValidationAppError(
                    "INVALID_SCENARIO",
                    "new_task_title, new_task_hours, and membership_id are required.",
                )
            if payload.membership_id not in sim_cals:
                avail_rows = await self.alloc_repo.get_availability(
                    tenant.org_id, payload.membership_id
                )
                sim_cals[payload.membership_id] = DeveloperCalendar(
                    membership_id=payload.membership_id,
                    weekly_hours={r.weekday: r.hours_per_day for r in avail_rows},
                    leave_dates=set(leaves_by_member.get(payload.membership_id, set())),
                )
            sim_tasks.append(
                SchedulableTask(
                    task_id=uuid4(),
                    title=payload.new_task_title,
                    estimated_hours=payload.new_task_hours,
                    priority="urgent",
                    due_date=horizon_start + timedelta(days=2),
                    membership_id=payload.membership_id,
                )
            )

        after_res = await run_in_threadpool(
            solve_project_schedule,
            sim_tasks,
            edges,
            sim_cals,
            horizon_start=horizon_start,
        )

        schedules = await self.sched_repo.list_schedules(tenant.org_id, project_id)
        base_id = schedules[0].id if schedules else None
        sim = Simulation(
            org_id=tenant.org_id,
            project_id=project_id,
            base_schedule_id=base_id,
            scenario_type=payload.scenario_type,
            scenario_payload=payload.model_dump(mode="json"),
            before_summary=_summarize_solve(before_res),
            after_summary=_summarize_solve(after_res),
            created_by_id=tenant.user_id,
        )
        self.session.add(sim)
        await self.session.flush()
        return SimulationResponse.model_validate(sim)

    async def apply_simulation(
        self, tenant: TenantContext, simulation_id: UUID
    ) -> ScheduleResponse:
        res = await self.session.execute(
            select(Simulation)
            .where(Simulation.org_id == tenant.org_id, Simulation.id == simulation_id)
            .with_for_update()
        )
        sim = res.scalar_one_or_none()
        if sim is None:
            raise NotFoundError("SIMULATION_NOT_FOUND", "Simulation not found.")
        scenario = SimulateRequest.model_validate(sim.scenario_payload)
        await self._check_scenario(tenant, sim.project_id, scenario)
        horizon = scenario.horizon_start or date.today()
        if sim.status == "applied":
            raise ConflictError("ALREADY_APPLIED", "Simulation already applied.")

        sp = sim.scenario_payload
        stype = sim.scenario_type
        if stype == "estimate_override" and sp.get("task_id"):
            task = await self.task_repo.get_task(
                tenant.org_id, UUID(str(sp["task_id"]))
            )
            if (
                task is not None
                and task.project_id == sim.project_id
                and sp.get("new_estimated_hours")
            ):
                task.estimated_hours = float(str(sp["new_estimated_hours"]))
        elif stype == "new_urgent_task" and sp.get("new_task_title"):
            new_t = await self.task_repo.create_task(
                org_id=tenant.org_id,
                project_id=sim.project_id,
                title=str(sp["new_task_title"]),
                description="Created from applied what-if simulation.",
                status="todo",
                priority="urgent",
                estimated_hours=float(str(sp.get("new_task_hours", 4.0))),
                due_date=horizon + timedelta(days=2),
                position=0,
                created_by_id=tenant.user_id,
            )
            if sp.get("membership_id"):
                await self.task_repo.add_assignment(
                    tenant.org_id,
                    sim.project_id,
                    new_t.id,
                    UUID(str(sp["membership_id"])),
                    tenant.user_id,
                )
        elif stype == "extra_leave" and sp.get("membership_id"):
            await self.alloc_repo.create_leave(
                tenant.org_id,
                UUID(str(sp["membership_id"])),
                date.fromisoformat(str(sp["leave_start"])),
                date.fromisoformat(str(sp["leave_end"])),
                reason="Applied from simulation",
                status="approved",
            )

        elif stype == "unavailable_member":
            raise ValidationAppError(
                "PREVIEW_ONLY",
                "Member unavailability is a preview. Apply a dated leave instead.",
            )

        await self.session.flush()
        from app.modules.scheduling.schemas import GenerateScheduleRequest

        new_sched = await SchedulingService(self.session).generate(
            tenant, sim.project_id, GenerateScheduleRequest(horizon_start=horizon)
        )
        sim.status = "applied"
        sim.applied_at = datetime.now(UTC)
        return new_sched

    async def evaluate_risks(
        self, tenant: TenantContext, project_id: UUID
    ) -> list[RiskAlertResponse]:
        await self.project_service._require_project_access(
            tenant, project_id, require_manage=True
        )
        await self.project_repo.lock_project(tenant.org_id, project_id)
        today = date.today()
        tasks, _ = await self.task_repo.list_tasks(
            tenant.org_id, project_id, status=None, priority=None, limit=500, offset=0
        )
        previous = await self.session.scalars(
            select(RiskAlert).where(
                RiskAlert.org_id == tenant.org_id, RiskAlert.project_id == project_id
            )
        )
        known = {(a.task_id, a.message): a for a in previous}
        alerts: list[RiskAlert] = []

        def record(alert: RiskAlert) -> None:
            existing = known.get((alert.task_id, alert.message))
            if existing is None:
                self.session.add(alert)
                alerts.append(alert)
            else:
                alerts.append(existing)

        for t in tasks:
            if t.status != "done" and t.due_date is not None and t.due_date < today:
                alert = RiskAlert(
                    org_id=tenant.org_id,
                    project_id=project_id,
                    task_id=t.id,
                    severity="critical" if t.priority in ("urgent", "high") else "high",
                    message=f"Task '{t.title}' is overdue (due {t.due_date}).",
                )
                record(alert)

        schedules = await self.sched_repo.list_schedules(tenant.org_id, project_id)
        if schedules:
            entries_res = await self.session.execute(
                select(ScheduleEntry).where(
                    ScheduleEntry.org_id == tenant.org_id,
                    ScheduleEntry.schedule_id == schedules[0].id,
                    ScheduleEntry.lateness_hours > 0,
                )
            )
            for entry in entries_res.scalars().all():
                alert = RiskAlert(
                    org_id=tenant.org_id,
                    project_id=project_id,
                    task_id=entry.task_id,
                    severity="high" if entry.lateness_hours >= 8 else "medium",
                    message=f"Scheduled task projected {entry.lateness_hours}h past deadline.",
                )
                record(alert)

        await self.session.flush()
        return [RiskAlertResponse.model_validate(a) for a in alerts]

    async def list_risks(
        self, tenant: TenantContext, project_id: UUID
    ) -> list[RiskAlertResponse]:
        await self.project_service._require_project_access(tenant, project_id)
        res = await self.session.execute(
            select(RiskAlert)
            .where(
                RiskAlert.org_id == tenant.org_id, RiskAlert.project_id == project_id
            )
            .order_by(RiskAlert.created_at.desc())
        )
        return [RiskAlertResponse.model_validate(a) for a in res.scalars().all()]

    async def acknowledge_risk(
        self, tenant: TenantContext, risk_id: UUID
    ) -> RiskAlertResponse:
        res = await self.session.execute(
            select(RiskAlert).where(
                RiskAlert.org_id == tenant.org_id, RiskAlert.id == risk_id
            )
        )
        alert = res.scalar_one_or_none()
        if alert is None:
            raise NotFoundError("RISK_NOT_FOUND", "Risk alert not found.")
        await self.project_service._require_project_access(
            tenant, alert.project_id, require_manage=True
        )
        alert.status = "acknowledged"
        return RiskAlertResponse.model_validate(alert)

    async def get_org_analytics(
        self, tenant: TenantContext, latencies_ms: list[float]
    ) -> OrgAnalyticsResponse:
        dec_res = await self.session.execute(
            select(RecommendationDecision.decision).where(
                RecommendationDecision.org_id == tenant.org_id
            )
        )
        decisions = list(dec_res.scalars().all())
        total_dec = len(decisions)
        acc_rate = (
            round(sum(1 for d in decisions if d == "accepted") / total_dec, 4)
            if total_dec > 0
            else None
        )

        task_res = await self.session.execute(
            select(Task.estimated_hours, Task.actual_hours).where(
                Task.org_id == tenant.org_id,
                Task.status == "done",
                Task.actual_hours.is_not(None),
            )
        )
        errors: list[float] = []
        for est, act in task_res.tuples().all():
            if act is not None and est > 0:
                errors.append(abs(float(act) - float(est)) / float(est) * 100.0)
        mean_err = round(sum(errors) / len(errors), 2) if errors else None

        open_risks_res = await self.session.execute(
            select(func.count(RiskAlert.id)).where(
                RiskAlert.org_id == tenant.org_id, RiskAlert.status == "open"
            )
        )
        open_risks = int(open_risks_res.scalar_one())

        p95 = 0.0
        if latencies_ms:
            sorted_lat = sorted(latencies_ms)
            idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))
            p95 = round(sorted_lat[idx], 2)

        return OrgAnalyticsResponse(
            recommendation_acceptance_rate=acc_rate,
            total_recommendation_decisions=total_dec,
            mean_estimate_error_pct=mean_err,
            completed_tasks_with_actuals=len(errors),
            api_p95_latency_ms=p95,
            open_risk_alerts=open_risks,
        )
