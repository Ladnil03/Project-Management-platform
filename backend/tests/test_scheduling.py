import os
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.db.session import set_tenant_context
from app.main import app, lifespan
from app.modules.scheduling.solver import (
    DeveloperCalendar,
    SchedulableTask,
    solve_project_schedule,
    validate_schedule_hard_constraints,
)
from app.relay import dispatch
from tests.job_helpers import deliver


def _cal(mid: object, leaves: set[date] | None = None) -> DeveloperCalendar:
    from uuid import UUID

    assert isinstance(mid, UUID)
    return DeveloperCalendar(
        membership_id=mid,
        weekly_hours={d: 8.0 if d < 5 else 0.0 for d in range(7)},
        leave_dates=leaves or set(),
    )


def test_feasible_schedule_and_independent_validation() -> None:
    dev1 = uuid4()
    dev2 = uuid4()
    t1, t2, t3 = uuid4(), uuid4(), uuid4()
    tasks = [
        SchedulableTask(t1, "Design", 4.0, "urgent", date(2026, 12, 28), dev1),
        SchedulableTask(t2, "Backend", 6.0, "high", date(2026, 12, 30), dev1),
        SchedulableTask(t3, "Frontend", 4.0, "medium", date(2026, 12, 30), dev2),
    ]
    edges = [(t1, t2), (t1, t3)]
    cals = {dev1: _cal(dev1), dev2: _cal(dev2)}

    res = solve_project_schedule(
        tasks=tasks,
        edges=edges,
        calendars=cals,
        horizon_start=date(2026, 12, 28),
    )
    assert res.solver_status in ("OPTIMAL", "FEASIBLE")
    assert len(res.entries) == 3

    violations = validate_schedule_hard_constraints(
        res.entries, {t.task_id: t for t in tasks}, edges, cals
    )
    assert violations == []


def test_infeasible_conflicting_pinned_tasks() -> None:
    dev1 = uuid4()
    t1, t2 = uuid4(), uuid4()
    pin_dt = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
    tasks = [
        SchedulableTask(
            t1, "Pin 1", 4.0, "high", None, dev1, is_pinned=True, pinned_start=pin_dt
        ),
        SchedulableTask(
            t2, "Pin 2", 4.0, "high", None, dev1, is_pinned=True, pinned_start=pin_dt
        ),
    ]
    res = solve_project_schedule(
        tasks=tasks,
        edges=[],
        calendars={dev1: _cal(dev1)},
        horizon_start=date(2026, 12, 28),
    )
    assert res.solver_status == "INFEASIBLE"
    assert res.error_message is not None


def test_cyclic_dependency_rejected_before_solver() -> None:
    dev1 = uuid4()
    t1, t2 = uuid4(), uuid4()
    tasks = [
        SchedulableTask(t1, "A", 4.0, "medium", None, dev1),
        SchedulableTask(t2, "B", 4.0, "medium", None, dev1),
    ]
    res = solve_project_schedule(
        tasks=tasks,
        edges=[(t1, t2), (t2, t1)],
        calendars={dev1: _cal(dev1)},
        horizon_start=date(2026, 12, 28),
    )
    assert res.solver_status == "MODEL_INVALID"
    assert "cycle" in (res.error_message or "").lower()


def test_weekend_leave_skipping_and_unassigned_warning() -> None:
    dev1 = uuid4()
    t1, t_unassigned = uuid4(), uuid4()
    # Dec 28 (Mon) is leave -> task must start Dec 29 (Tue)
    cals = {dev1: _cal(dev1, leaves={date(2026, 12, 28)})}
    tasks = [
        SchedulableTask(t1, "Assigned", 4.0, "medium", None, dev1),
        SchedulableTask(t_unassigned, "Unassigned", 4.0, "low", None, None),
    ]
    res = solve_project_schedule(
        tasks=tasks,
        edges=[],
        calendars=cals,
        horizon_start=date(2026, 12, 28),
    )
    assert res.solver_status == "OPTIMAL"
    assert len(res.entries) == 1
    assert res.entries[0].start_at.date() == date(2026, 12, 29)
    assert any("Unassigned" in w for w in res.warnings)


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_PG_TESTS") != "1",
    reason="Requires live PostgreSQL + Redis (set RUN_PG_TESTS=1 with isolated test services).",
)
async def test_phase2c_schedule_api_and_rls() -> None:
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
                "email": f"sched-a-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "Sched Owner A",
            },
        )
        token_a = reg_a.json()["access_token"]
        reg_b = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"sched-b-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "Sched Owner B",
            },
        )
        token_b = reg_b.json()["access_token"]

        org_a = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": f"Sched Org A {suffix}"},
            )
        ).json()
        org_b = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"name": f"Sched Org B {suffix}"},
            )
        ).json()
        proj = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": "Sched Project"},
            )
        ).json()
        t1 = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects/{proj['id']}/tasks",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"title": "Task 1", "estimated_hours": 4.0},
            )
        ).json()
        await client.post(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t1['id']}/assignments",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"membership_id": org_a["membership_id"]},
        )

        gen = await client.post(
            f"/api/v1/orgs/{org_a['id']}/projects/{proj['id']}/schedules/generate",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"horizon_start": "2026-12-28"},
        )
        assert gen.status_code == 202
        job_id = gen.json()["id"]
        url = f"/api/v1/orgs/{org_a['id']}/jobs/{job_id}"
        headers = {"Authorization": f"Bearer {token_a}"}
        assert (await client.get(url, headers=headers)).json()["status"] == "queued"
        assert (
            await client.get(url, headers={"Authorization": f"Bearer {token_b}"})
        ).status_code == 403

        def offline(queue: str, org: UUID, job: UUID) -> None:
            raise ConnectionError("broker offline")

        async with app.state.session_factory() as session:
            assert await dispatch(session.bind, offline) == 1
            async with session.begin():
                await set_tenant_context(session, UUID(org_a["id"]))
                await session.execute(
                    text("UPDATE job_outbox SET available_at=now() WHERE job_id=:job"),
                    {"job": job_id},
                )
        stats = await client.get(
            f"/api/v1/orgs/{org_a['id']}/operations/metrics", headers=headers
        )
        assert stats.json()["pending"] == 1
        result = await deliver(app, org_a["id"], job_id, "scheduling")
        assert (await client.get(url, headers=headers)).json()[
            "result_payload"
        ] == result
        sched_id = result["id"]
        assert result["status"] == "draft"
        assert len(result["entries"]) == 1

        app_resp = await client.post(
            f"/api/v1/orgs/{org_a['id']}/schedules/{sched_id}/approve",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert app_resp.status_code == 200
        assert app_resp.json()["status"] == "approved"

        # RLS check: Org B cannot read Org A's schedule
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
                        text("SELECT id FROM schedules WHERE org_id = :oid"),
                        {"oid": org_a["id"]},
                    )
                ).fetchall()
                assert rows == []
        finally:
            await engine.dispose()
