from dataclasses import dataclass, field
from datetime import date, timedelta
from uuid import UUID

from app.modules.allocation.embeddings import cosine_similarity_normalized


@dataclass(slots=True)
class ScoringWeights:
    skill: float = 0.40
    availability: float = 0.30
    performance: float = 0.20
    priority: float = 0.10


@dataclass(slots=True)
class HistoricalTaskSample:
    estimated_hours: float
    actual_hours: float
    skill_names: set[str]


@dataclass(slots=True)
class CandidateInput:
    membership_id: UUID
    full_name: str
    email: str
    skills: set[str]
    skill_embeddings: list[list[float]]
    weekly_hours: dict[int, float]  # weekday 0..6 -> hours_per_day
    leave_dates: set[date]
    assigned_hours_in_window: float
    history: list[HistoricalTaskSample]


@dataclass(slots=True)
class TaskScoringInput:
    task_id: UUID
    estimated_hours: float
    priority: str
    required_skills: set[str]
    task_skill_embeddings: list[list[float]]
    window_start: date
    window_end: date


@dataclass(slots=True)
class ScoredCandidate:
    membership_id: UUID
    full_name: str
    email: str
    total_score: float
    skill_match: float
    availability: float
    past_performance: float
    priority_fit: float
    matched_skills: list[str]
    missing_skills: list[str]
    available_hours: float
    earliest_start: date | None
    explanation: str
    warnings: list[str] = field(default_factory=list)


def _mean_embedding(vectors: list[list[float]]) -> list[float] | None:
    if not vectors:
        return None
    dim = len(vectors[0])
    return [sum(v[i] for v in vectors) / len(vectors) for i in range(dim)]


def compute_skill_match(
    required_skills: set[str],
    candidate_skills: set[str],
    task_embeddings: list[list[float]],
    candidate_embeddings: list[list[float]],
) -> tuple[float, list[str], list[str]]:
    if not required_skills:
        return 1.0, [], []
    matched = sorted(required_skills & candidate_skills)
    missing = sorted(required_skills - candidate_skills)
    coverage = len(matched) / len(required_skills)

    sim = cosine_similarity_normalized(
        _mean_embedding(task_embeddings),
        _mean_embedding(candidate_embeddings),
    )
    if sim is None:
        return round(coverage, 4), matched, missing
    score = 0.60 * coverage + 0.40 * sim
    return round(max(0.0, min(1.0, score)), 4), matched, missing


def compute_window_capacity(
    weekly_hours: dict[int, float],
    leave_dates: set[date],
    assigned_hours_in_window: float,
    window_start: date,
    window_end: date,
) -> tuple[float, float, date | None, bool]:
    """Return (total_working_hours, free_hours, earliest_start, on_full_leave)."""
    if window_end < window_start:
        return 0.0, 0.0, None, False

    total_working = 0.0
    non_leave_working_days = 0
    total_working_days = 0
    earliest_free_day: date | None = None

    cur = window_start
    while cur <= window_end:
        hrs = weekly_hours.get(cur.weekday(), 8.0 if cur.weekday() < 5 else 0.0)
        if hrs > 0:
            total_working_days += 1
            if cur not in leave_dates:
                non_leave_working_days += 1
                total_working += hrs
                if earliest_free_day is None:
                    earliest_free_day = cur
        cur += timedelta(days=1)

    on_full_leave = total_working_days > 0 and non_leave_working_days == 0
    free_hours = max(0.0, total_working - max(0.0, assigned_hours_in_window))

    # Advance earliest_start past already-assigned hours
    earliest_start: date | None = None
    if free_hours > 0 and earliest_free_day is not None:
        remaining_booked = max(0.0, assigned_hours_in_window)
        cur = window_start
        while cur <= window_end:
            hrs = weekly_hours.get(cur.weekday(), 8.0 if cur.weekday() < 5 else 0.0)
            if hrs > 0 and cur not in leave_dates:
                if remaining_booked < hrs:
                    earliest_start = cur
                    break
                remaining_booked -= hrs
            cur += timedelta(days=1)

    return total_working, round(free_hours, 2), earliest_start, on_full_leave


def compute_availability_score(free_hours: float, estimated_hours: float) -> float:
    if estimated_hours <= 0 or free_hours <= 0:
        return 0.0
    return round(min(1.0, free_hours / estimated_hours), 4)


def compute_past_performance(
    required_skills: set[str], history: list[HistoricalTaskSample]
) -> float:
    relevant = [
        h
        for h in history
        if h.actual_hours > 0
        and h.estimated_hours > 0
        and (not required_skills or bool(h.skill_names & required_skills))
    ]
    if len(relevant) < 2:
        return 0.5
    accuracies = [
        max(
            0.0,
            1.0
            - min(
                1.0,
                abs(h.actual_hours - h.estimated_hours) / max(h.estimated_hours, 1.0),
            ),
        )
        for h in relevant
    ]
    return round(sum(accuracies) / len(accuracies), 4)


def compute_priority_fit(
    priority: str,
    availability_score: float,
    earliest_start: date | None,
    window_start: date,
    window_end: date,
) -> float:
    if priority in ("urgent", "high"):
        if earliest_start is None:
            return 0.0
        total_days = max(1, (window_end - window_start).days + 1)
        delay_days = max(0, (earliest_start - window_start).days)
        return round(max(0.0, 1.0 - (delay_days / total_days)), 4)
    return round(0.5 + 0.5 * availability_score, 4)


def score_candidates(
    task: TaskScoringInput,
    candidates: list[CandidateInput],
    weights: ScoringWeights,
    top_k: int = 3,
) -> list[ScoredCandidate]:
    scored: list[ScoredCandidate] = []
    for cand in candidates:
        total_working, free_hours, earliest_start, on_full_leave = (
            compute_window_capacity(
                cand.weekly_hours,
                cand.leave_dates,
                cand.assigned_hours_in_window,
                task.window_start,
                task.window_end,
            )
        )
        if on_full_leave:
            continue

        skill_match, matched, missing = compute_skill_match(
            task.required_skills,
            cand.skills,
            task.task_skill_embeddings,
            cand.skill_embeddings,
        )
        avail = compute_availability_score(free_hours, task.estimated_hours)
        perf = compute_past_performance(task.required_skills, cand.history)
        prio = compute_priority_fit(
            task.priority, avail, earliest_start, task.window_start, task.window_end
        )

        total = (
            weights.skill * skill_match
            + weights.availability * avail
            + weights.performance * perf
            + weights.priority * prio
        )
        warnings: list[str] = []
        if total_working == 0.0 or free_hours == 0.0:
            warnings.append("Zero available capacity in task window.")
        elif free_hours < task.estimated_hours:
            warnings.append(
                f"Only {free_hours:.1f}h free for {task.estimated_hours:.1f}h task."
            )
        if missing:
            warnings.append(f"Missing skills: {', '.join(missing)}.")

        explanation = (
            f"Skill match {skill_match:.2f} ({len(matched)}/{max(len(task.required_skills), 1)} skills), "
            f"Availability {avail:.2f} ({free_hours:.1f}h free), "
            f"History {perf:.2f}, Priority fit {prio:.2f}."
        )
        scored.append(
            ScoredCandidate(
                membership_id=cand.membership_id,
                full_name=cand.full_name,
                email=cand.email,
                total_score=round(total, 4),
                skill_match=skill_match,
                availability=avail,
                past_performance=perf,
                priority_fit=prio,
                matched_skills=matched,
                missing_skills=missing,
                available_hours=free_hours,
                earliest_start=earliest_start,
                explanation=explanation,
                warnings=warnings,
            )
        )

    scored.sort(
        key=lambda c: (
            -c.total_score,
            -c.availability,
            -c.skill_match,
            str(c.membership_id),
        )
    )
    return scored[:top_k]
