import os
from datetime import date, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.main import app, lifespan
from app.modules.allocation.embeddings import MockEmbeddingProvider
from app.modules.allocation.schemas import AllocationWeightsSchema
from app.modules.allocation.scorer import (
    CandidateInput,
    HistoricalTaskSample,
    ScoringWeights,
    TaskScoringInput,
    score_candidates,
)


def _cand(
    mid: UUID,
    skills: set[str] | None = None,
    weekly_hours: dict[int, float] | None = None,
    leave_dates: set[date] | None = None,
    booked: float = 0.0,
    history: list[HistoricalTaskSample] | None = None,
    with_embeddings: bool = True,
) -> CandidateInput:
    emb = MockEmbeddingProvider()
    s = skills if skills is not None else {"python"}
    return CandidateInput(
        membership_id=mid,
        full_name=f"Dev {str(mid)[:4]}",
        email="dev@example.com",
        skills=s,
        skill_embeddings=[emb.embed(x) for x in s] if with_embeddings else [],
        weekly_hours=weekly_hours
        if weekly_hours is not None
        else {d: 8.0 if d < 5 else 0.0 for d in range(7)},
        leave_dates=leave_dates or set(),
        assigned_hours_in_window=booked,
        history=history or [],
    )


def _task(
    skills: set[str] | None = None,
    hours: float = 8.0,
    priority: str = "medium",
    with_embeddings: bool = True,
) -> TaskScoringInput:
    emb = MockEmbeddingProvider()
    s = skills if skills is not None else {"python"}
    return TaskScoringInput(
        task_id=uuid4(),
        estimated_hours=hours,
        priority=priority,
        required_skills=s,
        task_skill_embeddings=[emb.embed(x) for x in s] if with_embeddings else [],
        window_start=date(2026, 12, 28),  # Monday
        window_end=date(2027, 1, 1),  # Friday (5 working days = 40h)
    )


def test_no_eligible_developer_and_full_leave() -> None:
    task = _task()
    full_leave = {date(2026, 12, 28) + timedelta(days=i) for i in range(5)}
    assert score_candidates(task, [], ScoringWeights()) == []
    assert (
        score_candidates(
            task, [_cand(uuid4(), leave_dates=full_leave)], ScoringWeights()
        )
        == []
    )


def test_fewer_than_three_and_equal_scores_tie_break() -> None:
    m_high = UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")
    m_low = UUID("00000000-0000-0000-0000-000000000001")
    res = score_candidates(_task(), [_cand(m_high), _cand(m_low)], ScoringWeights())
    assert len(res) == 2
    assert res[0].total_score == res[1].total_score
    assert res[0].membership_id == m_low


def test_cold_start_and_missing_skill_history() -> None:
    c_cold = _cand(uuid4(), history=[])
    c_one = _cand(
        uuid4(),
        history=[
            HistoricalTaskSample(
                estimated_hours=4.0, actual_hours=4.0, skill_names={"python"}
            )
        ],
    )
    res = score_candidates(_task(), [c_cold, c_one], ScoringWeights())
    assert res[0].past_performance == 0.5
    assert res[1].past_performance == 0.5


def test_missing_embeddings_falls_back_cleanly() -> None:
    task = _task(skills={"python", "fastapi"}, with_embeddings=False)
    cand = _cand(uuid4(), skills={"python"}, with_embeddings=False)
    res = score_candidates(task, [cand], ScoringWeights())
    assert res[0].skill_match == 0.5


def test_zero_availability_and_fully_booked_no_div_zero() -> None:
    zero_hours = dict.fromkeys(range(7), 0.0)
    c_zero = _cand(uuid4(), weekly_hours=zero_hours)
    c_booked = _cand(uuid4(), booked=100.0)
    res = score_candidates(_task(), [c_zero, c_booked], ScoringWeights())
    assert len(res) == 2
    assert all(r.availability == 0.0 for r in res)
    assert all("Zero available capacity" in " ".join(r.warnings) for r in res)


def test_partial_leave_reduces_available_hours() -> None:
    partial_leave = {date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30)}
    cand = _cand(uuid4(), leave_dates=partial_leave)
    res = score_candidates(_task(hours=20.0), [cand], ScoringWeights())
    assert len(res) == 1
    assert res[0].available_hours == 16.0
    assert res[0].availability == 0.8


def test_invalid_weight_configuration() -> None:
    with pytest.raises(ValidationError):
        AllocationWeightsSchema(
            w_skill=0.5, w_availability=0.5, w_performance=0.2, w_priority=0.0
        )
    with pytest.raises(ValidationError):
        AllocationWeightsSchema(
            w_skill=-0.1, w_availability=0.5, w_performance=0.4, w_priority=0.2
        )


def test_repeated_execution_identical_outputs() -> None:
    task = _task()
    cands = [_cand(uuid4(), skills={"python"}), _cand(uuid4(), skills={"react"})]
    w = ScoringWeights()
    r1 = score_candidates(task, cands, w)
    r2 = score_candidates(task, cands, w)
    assert [(x.membership_id, x.total_score) for x in r1] == [
        (x.membership_id, x.total_score) for x in r2
    ]


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_PG_TESTS") != "1",
    reason="Requires live PostgreSQL + Redis (set RUN_PG_TESTS=1 with isolated test services).",
)
async def test_phase2b_stale_recommendation_and_rls() -> None:
    async with (
        lifespan(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        suffix = uuid4().hex[:8]
        reg_a = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"alloc-a-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "Alloc Owner A",
            },
        )
        token_a = reg_a.json()["access_token"]
        reg_b = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"alloc-b-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "Alloc Owner B",
            },
        )
        token_b = reg_b.json()["access_token"]

        org_a = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": f"Alloc Org A {suffix}"},
            )
        ).json()
        org_b = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"name": f"Alloc Org B {suffix}"},
            )
        ).json()

        # Set skills for Owner A
        sk = await client.put(
            f"/api/v1/orgs/{org_a['id']}/members/me/skills",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"skills": ["python", "fastapi"]},
        )
        assert sk.status_code == 200

        proj = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": "Alloc Project"},
            )
        ).json()
        task = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects/{proj['id']}/tasks",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "title": "Build API",
                    "estimated_hours": 8.0,
                    "priority": "urgent",
                },
            )
        ).json()
        await client.put(
            f"/api/v1/orgs/{org_a['id']}/tasks/{task['id']}/skills",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"skills": ["python"]},
        )

        # Generate recommendation for window Dec 28 - Jan 1
        rec_resp = await client.post(
            f"/api/v1/orgs/{org_a['id']}/tasks/{task['id']}/recommendations",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"window_start": "2026-12-28", "window_end": "2027-01-01"},
        )
        assert rec_resp.status_code == 200
        recs = rec_resp.json()
        assert len(recs) == 1
        rec_id = recs[0]["id"]

        # Developer goes on leave for the entire window -> stale recommendation!
        lv = await client.post(
            f"/api/v1/orgs/{org_a['id']}/leaves",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "start_date": "2026-12-28",
                "end_date": "2027-01-01",
                "reason": "Vacation",
            },
        )
        assert lv.status_code == 201

        stale = await client.post(
            f"/api/v1/orgs/{org_a['id']}/recommendations/{rec_id}/decide",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "decision": "accepted",
                "window_start": "2026-12-28",
                "window_end": "2027-01-01",
            },
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "STALE_RECOMMENDATION"

        # RLS check: Org B cannot see Org A's skills or leaves
        settings = Settings()
        engine = create_async_engine(
            settings.database_url, connect_args=settings.db_connect_args
        )
        try:
            async with engine.connect() as conn, conn.begin():
                await conn.execute(
                    text("SELECT set_config('app.current_org_id', :oid, true)"),
                    {"oid": org_b["id"]},
                )
                rows = (
                    await conn.execute(
                        text("SELECT id FROM skills WHERE org_id = :oid"),
                        {"oid": org_a["id"]},
                    )
                ).fetchall()
                assert rows == []
        finally:
            await engine.dispose()
