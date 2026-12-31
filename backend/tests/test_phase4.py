import os
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.main import app, lifespan
from tests.job_helpers import deliver


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_PG_TESTS") != "1",
    reason="Requires live PostgreSQL + Redis (set RUN_PG_TESTS=1 with isolated test services).",
)
async def test_phase4_simulation_risks_analytics_and_rls() -> None:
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
                "email": f"p4-a-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "P4 Owner A",
            },
        )
        token_a = reg_a.json()["access_token"]
        reg_b = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"p4-b-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "P4 Owner B",
            },
        )
        token_b = reg_b.json()["access_token"]

        org_a = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": f"P4 Org A {suffix}"},
            )
        ).json()
        org_b = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"name": f"P4 Org B {suffix}"},
            )
        ).json()
        proj = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": "P4 Project"},
            )
        ).json()
        t1 = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects/{proj['id']}/tasks",
                headers={"Authorization": f"Bearer {token_a}"},
                json={
                    "title": "Overdue Task",
                    "estimated_hours": 4.0,
                    "due_date": "2020-01-01",
                },
            )
        ).json()
        await client.post(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t1['id']}/assignments",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"membership_id": org_a["membership_id"]},
        )

        # 1. What-if simulation does NOT mutate active schedules
        other_project = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": "Unrelated project"},
            )
        ).json()
        invalid = await client.post(
            f"/api/v1/orgs/{org_a['id']}/projects/{other_project['id']}/schedules/simulate",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "scenario_type": "estimate_override",
                "task_id": t1["id"],
                "new_estimated_hours": 10,
            },
        )
        assert invalid.status_code == 422

        sim = await client.post(
            f"/api/v1/orgs/{org_a['id']}/projects/{proj['id']}/schedules/simulate",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "scenario_type": "estimate_override",
                "task_id": t1["id"],
                "new_estimated_hours": 12.0,
            },
        )
        assert sim.status_code == 202
        result = await deliver(app, org_a["id"], sim.json()["id"], "scheduling")
        sim_id = result["id"]
        assert result["status"] == "draft"

        schedules_before = (
            await client.get(
                f"/api/v1/orgs/{org_a['id']}/projects/{proj['id']}/schedules",
                headers={"Authorization": f"Bearer {token_a}"},
            )
        ).json()
        assert schedules_before == []

        # Apply simulation -> creates schedule & updates task estimate
        applied = await client.post(
            f"/api/v1/orgs/{org_a['id']}/simulations/{sim_id}/apply",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert applied.status_code == 202
        await deliver(app, org_a["id"], applied.json()["id"], "scheduling")

        # 2. Risk evaluation & acknowledgement
        risks = await client.post(
            f"/api/v1/orgs/{org_a['id']}/projects/{proj['id']}/risks/evaluate",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert risks.status_code == 200
        assert len(risks.json()) >= 1
        ack = await client.patch(
            f"/api/v1/orgs/{org_a['id']}/risks/{risks.json()[0]['id']}/acknowledge",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert ack.status_code == 200
        assert ack.json()["status"] == "acknowledged"

        # 3. Analytics endpoint
        analytics = await client.get(
            f"/api/v1/orgs/{org_a['id']}/analytics",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert analytics.status_code == 200
        assert "api_p95_latency_ms" in analytics.json()

        # 4. RLS check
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
                        text("SELECT id FROM simulations WHERE org_id = :oid"),
                        {"oid": org_a["id"]},
                    )
                ).fetchall()
                assert rows == []
        finally:
            await engine.dispose()
