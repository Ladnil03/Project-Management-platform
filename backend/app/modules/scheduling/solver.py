import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from ortools.sat.python import cp_model

PRIORITY_WEIGHTS: dict[str, int] = {
    "low": 1,
    "medium": 2,
    "high": 4,
    "urgent": 8,
}


@dataclass(slots=True)
class DeveloperCalendar:
    membership_id: UUID
    weekly_hours: dict[int, float]  # weekday 0..6 -> hours
    leave_dates: set[date]


@dataclass(slots=True)
class SchedulableTask:
    task_id: UUID
    title: str
    estimated_hours: float
    priority: str
    due_date: date | None
    membership_id: UUID | None
    is_pinned: bool = False
    pinned_start: datetime | None = None


@dataclass(slots=True)
class ScheduledSlot:
    task_id: UUID
    membership_id: UUID
    start_at: datetime
    end_at: datetime
    lateness_hours: int


@dataclass(slots=True)
class SolveResult:
    solver_status: str  # OPTIMAL | FEASIBLE | INFEASIBLE | MODEL_INVALID | UNKNOWN
    objective_value: float
    entries: list[ScheduledSlot] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error_message: str | None = None


def detect_dependency_cycle(
    task_ids: list[UUID], edges: list[tuple[UUID, UUID]]
) -> bool:
    id_set = set(task_ids)
    adj: dict[UUID, list[UUID]] = defaultdict(list)
    in_deg: dict[UUID, int] = {tid: 0 for tid in task_ids}
    for pred, succ in edges:
        if pred in id_set and succ in id_set:
            adj[pred].append(succ)
            in_deg[succ] += 1
    q: deque[UUID] = deque(tid for tid, deg in in_deg.items() if deg == 0)
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                q.append(nxt)
    return visited != len(task_ids)


def build_working_slots(
    horizon_start: date,
    horizon_days: int,
    cal: DeveloperCalendar,
    workday_start_hour: int = 9,
) -> list[datetime]:
    slots: list[datetime] = []
    for offset in range(horizon_days):
        day = horizon_start + timedelta(days=offset)
        if day in cal.leave_dates:
            continue
        hrs = int(
            cal.weekly_hours.get(day.weekday(), 8.0 if day.weekday() < 5 else 0.0)
        )
        for h in range(min(hrs, 24 - workday_start_hour)):
            slots.append(
                datetime.combine(
                    day, time(hour=workday_start_hour + h, minute=0), tzinfo=UTC
                )
            )
    return slots


def validate_schedule_hard_constraints(
    entries: list[ScheduledSlot],
    tasks_by_id: dict[UUID, SchedulableTask],
    edges: list[tuple[UUID, UUID]],
    calendars: dict[UUID, DeveloperCalendar],
) -> list[str]:
    """Independently verify that a generated schedule satisfies all hard constraints."""
    violations: list[str] = []
    entry_map = {e.task_id: e for e in entries}

    # 1. Dependency ordering
    for pred_id, succ_id in edges:
        if (
            pred_id in entry_map
            and succ_id in entry_map
            and entry_map[pred_id].end_at > entry_map[succ_id].start_at
        ):
            violations.append(
                f"Dependency violated: {pred_id} ends after {succ_id} starts."
            )

    # 2. No overlapping tasks per developer
    by_dev: dict[UUID, list[ScheduledSlot]] = defaultdict(list)
    for e in entries:
        by_dev[e.membership_id].append(e)
    for mid, dev_entries in by_dev.items():
        dev_entries.sort(key=lambda x: x.start_at)
        for i in range(len(dev_entries) - 1):
            if dev_entries[i].end_at > dev_entries[i + 1].start_at:
                violations.append(f"Developer {mid} has overlapping tasks.")

    # 3. Pinned tasks & leave/working-day checks
    for e in entries:
        t = tasks_by_id[e.task_id]
        if t.is_pinned and t.pinned_start is not None:
            pinned_utc = t.pinned_start.astimezone(UTC).replace(
                minute=0, second=0, microsecond=0
            )
            if e.start_at != pinned_utc:
                violations.append(
                    f"Pinned task {t.task_id} started at {e.start_at} instead of {pinned_utc}."
                )
        cal = calendars.get(e.membership_id)
        if cal is not None and e.start_at.date() in cal.leave_dates:
            violations.append(
                f"Task {e.task_id} starts on developer leave date {e.start_at.date()}."
            )
    return violations


def solve_project_schedule(
    tasks: list[SchedulableTask],
    edges: list[tuple[UUID, UUID]],
    calendars: dict[UUID, DeveloperCalendar],
    horizon_start: date,
    horizon_days: int = 90,
    time_limit_seconds: float = 10.0,
) -> SolveResult:
    if detect_dependency_cycle([t.task_id for t in tasks], edges):
        return SolveResult(
            solver_status="MODEL_INVALID",
            objective_value=0.0,
            error_message="Dependency cycle detected. Resolve cycles before scheduling.",
        )

    warnings: list[str] = []
    schedulable: list[SchedulableTask] = []
    for t in tasks:
        if t.membership_id is None:
            warnings.append(f"Skipped unassigned task: {t.title}")
            continue
        schedulable.append(t)

    if not schedulable:
        return SolveResult(
            solver_status="OPTIMAL",
            objective_value=0.0,
            entries=[],
            warnings=warnings or ["No assigned tasks to schedule."],
        )

    origin_dt = datetime.combine(horizon_start, time(0, 0), tzinfo=UTC)
    max_global_hour = horizon_days * 24

    dev_slots: dict[UUID, list[datetime]] = {}
    dev_start_hours: dict[UUID, list[int]] = {}
    dev_end_hours: dict[UUID, list[int]] = {}
    for t in schedulable:
        assert t.membership_id is not None
        mid = t.membership_id
        if mid not in dev_slots:
            cal = calendars.get(
                mid,
                DeveloperCalendar(
                    membership_id=mid,
                    weekly_hours={d: 8.0 if d < 5 else 0.0 for d in range(7)},
                    leave_dates=set(),
                ),
            )
            slots = build_working_slots(horizon_start, horizon_days, cal)
            dev_slots[mid] = slots
            dev_start_hours[mid] = [
                int((s - origin_dt).total_seconds() // 3600) for s in slots
            ]
            dev_end_hours[mid] = [h + 1 for h in dev_start_hours[mid]]

    model = cp_model.CpModel()
    task_vars: dict[
        UUID,
        tuple[cp_model.IntVar, cp_model.IntVar, cp_model.IntVar, cp_model.IntVar, int],
    ] = {}
    dev_intervals: dict[UUID, list[cp_model.IntervalVar]] = defaultdict(list)
    objective_terms: list[cp_model.LinearExpr] = []

    for t in schedulable:
        assert t.membership_id is not None
        mid = t.membership_id
        slots = dev_slots[mid]
        dur = max(1, math.ceil(t.estimated_hours))
        if len(slots) < dur:
            return SolveResult(
                solver_status="INFEASIBLE",
                objective_value=0.0,
                warnings=warnings,
                error_message=f"Developer has insufficient working hours in {horizon_days}-day horizon for '{t.title}'.",
            )

        max_slot_idx = len(slots) - dur
        w_start = model.new_int_var(0, max_slot_idx, f"ws_{t.task_id}")
        w_end = model.new_int_var(dur, len(slots), f"we_{t.task_id}")
        interval = model.new_interval_var(w_start, dur, w_end, f"iv_{t.task_id}")
        dev_intervals[mid].append(interval)

        g_start = model.new_int_var(0, max_global_hour, f"gs_{t.task_id}")
        g_end = model.new_int_var(0, max_global_hour, f"ge_{t.task_id}")
        w_last = model.new_int_var(dur - 1, len(slots) - 1, f"wl_{t.task_id}")
        model.add(w_last == w_start + dur - 1)
        model.add_element(w_start, dev_start_hours[mid], g_start)
        model.add_element(w_last, dev_end_hours[mid], g_end)

        if t.is_pinned and t.pinned_start is not None:
            pinned_utc = t.pinned_start.astimezone(UTC).replace(
                minute=0, second=0, microsecond=0
            )
            slot_idx = next((i for i, dt in enumerate(slots) if dt == pinned_utc), None)
            if slot_idx is None or slot_idx > max_slot_idx:
                return SolveResult(
                    solver_status="INFEASIBLE",
                    objective_value=0.0,
                    warnings=warnings,
                    error_message=f"Pinned start {pinned_utc.isoformat()} for '{t.title}' falls outside developer working hours.",
                )
            model.add(w_start == slot_idx)

        weight = PRIORITY_WEIGHTS.get(t.priority, 2)
        if t.due_date is not None:
            deadline_dt = datetime.combine(t.due_date, time(17, 0), tzinfo=UTC)
            deadline_gh = max(0, int((deadline_dt - origin_dt).total_seconds() // 3600))
            lateness = model.new_int_var(0, max_global_hour, f"late_{t.task_id}")
            model.add(lateness >= g_end - deadline_gh)
            objective_terms.append(weight * 100 * lateness)
        objective_terms.append(g_end)
        task_vars[t.task_id] = (w_start, w_end, g_start, g_end, dur)

    for intervals in dev_intervals.values():
        model.add_no_overlap(intervals)

    for pred_id, succ_id in edges:
        if pred_id in task_vars and succ_id in task_vars:
            _, _, _, pred_ge, _ = task_vars[pred_id]
            _, _, succ_gs, _, _ = task_vars[succ_id]
            model.add(pred_ge <= succ_gs)

    if objective_terms:
        model.minimize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 4
    status_code = solver.solve(model)

    status_map = {
        cp_model.OPTIMAL: "OPTIMAL",
        cp_model.FEASIBLE: "FEASIBLE",
        cp_model.INFEASIBLE: "INFEASIBLE",
        cp_model.MODEL_INVALID: "MODEL_INVALID",
        cp_model.UNKNOWN: "UNKNOWN",
    }
    status_str = status_map.get(status_code, "UNKNOWN")
    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return SolveResult(
            solver_status=status_str,
            objective_value=0.0,
            warnings=warnings,
            error_message=f"Solver finished with status {status_str}: no valid schedule found.",
        )

    entries: list[ScheduledSlot] = []
    for t in schedulable:
        assert t.membership_id is not None
        w_start, _, _, g_end, dur = task_vars[t.task_id]
        ws_val = solver.value(w_start)
        ge_val = solver.value(g_end)
        slots = dev_slots[t.membership_id]
        start_at = slots[ws_val]
        end_at = slots[ws_val + dur - 1] + timedelta(hours=1)
        late_hrs = 0
        if t.due_date is not None:
            deadline_dt = datetime.combine(t.due_date, time(17, 0), tzinfo=UTC)
            deadline_gh = max(0, int((deadline_dt - origin_dt).total_seconds() // 3600))
            late_hrs = max(0, ge_val - deadline_gh)
        entries.append(
            ScheduledSlot(
                task_id=t.task_id,
                membership_id=t.membership_id,
                start_at=start_at,
                end_at=end_at,
                lateness_hours=late_hrs,
            )
        )

    tasks_by_id = {t.task_id: t for t in schedulable}
    violations = validate_schedule_hard_constraints(
        entries, tasks_by_id, edges, calendars
    )
    if violations:
        return SolveResult(
            solver_status="MODEL_INVALID",
            objective_value=0.0,
            warnings=warnings,
            error_message="; ".join(violations),
        )

    return SolveResult(
        solver_status=status_str,
        objective_value=float(solver.objective_value),
        entries=entries,
        warnings=warnings,
    )
