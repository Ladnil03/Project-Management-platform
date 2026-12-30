import os
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.main import app, lifespan

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_PG_TESTS") != "1",
    reason="Requires live PostgreSQL + Redis (set RUN_PG_TESTS=1 with isolated test services).",
)


@pytest.mark.asyncio
async def test_phase1_end_to_end_and_rls_isolation() -> None:
    async with (
        lifespan(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        suffix = uuid4().hex[:8]
        # 1. Register Owner A, Member A, Owner B
        r_a = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"owner-a-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "Owner A",
            },
        )
        assert r_a.status_code == 201
        duplicate = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f" Owner-A-{suffix}@example.com ",
                "password": "Password123!",
                "full_name": "Same User",
            },
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "EMAIL_EXISTS"
        token_a = r_a.json()["access_token"]
        csrf_a = r_a.cookies["csrf_token"]

        # Refresh rotation & reuse detection
        ref1 = await client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf_a},
        )
        assert ref1.status_code == 200
        token_a = ref1.json()["access_token"]

        # Missing CSRF must fail
        bad_csrf = await client.post("/api/v1/auth/refresh")
        assert bad_csrf.status_code == 403

        # A replay must commit the family revocation even though it returns 401.
        rotated = ref1.cookies["refresh_token"]
        next_csrf = ref1.cookies["csrf_token"]

        async def replay(token: str, csrf: str) -> httpx.Response:
            return await client.post(
                "/api/v1/auth/refresh",
                headers={
                    "Cookie": f"refresh_token={token}; csrf_token={csrf}",
                    "X-CSRF-Token": csrf,
                },
            )

        reused = await replay(r_a.cookies["refresh_token"], csrf_a)
        assert reused.status_code == 401
        assert reused.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"
        assert any("Max-Age=0" in c for c in reused.headers.get_list("set-cookie"))
        assert (await replay(rotated, next_csrf)).status_code == 401

        r_m = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"member-a-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "Member A",
            },
        )
        assert r_m.status_code == 201
        token_m = r_m.json()["access_token"]

        r_b = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"owner-b-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "Owner B",
            },
        )
        assert r_b.status_code == 201
        token_b = r_b.json()["access_token"]

        # 2. Create Org A & Org B
        org_a = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": f"Org A {suffix}"},
            )
        ).json()
        org_b = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"name": f"Org B {suffix}"},
            )
        ).json()

        # Invite Member A to Org A and accept
        inv = await client.post(
            f"/api/v1/orgs/{org_a['id']}/invitations",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"email": f"member-a-{suffix}@example.com", "role": "member"},
        )
        assert inv.status_code == 201
        acc = await client.post(
            "/api/v1/invitations/accept",
            headers={"Authorization": f"Bearer {token_m}"},
            json={"token": inv.json()["invite_token"]},
        )
        assert acc.status_code == 200
        member_membership_id = acc.json()["membership_id"]

        # 3. Create Org-visible and Private projects in Org A
        p_org = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": "Public Org Project", "visibility": "org"},
            )
        ).json()
        p_priv = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": "Private Project", "visibility": "private"},
            )
        ).json()

        assert p_priv["visibility"] == "private"

        # Member A sees p_org, not p_priv
        m_projects = (
            await client.get(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_m}"},
            )
        ).json()["items"]
        assert [p["id"] for p in m_projects] == [p_org["id"]]

        # Member A cannot create project (RBAC)
        m_create = await client.post(
            f"/api/v1/orgs/{org_a['id']}/projects",
            headers={"Authorization": f"Bearer {token_m}"},
            json={"name": "Unauthorized"},
        )
        assert m_create.status_code == 403

        # 4. Cross-tenant isolation via API: Owner B cannot access Org A project
        cross_read = await client.get(
            f"/api/v1/orgs/{org_a['id']}/projects/{p_org['id']}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert cross_read.status_code == 403

        # 5. Tasks, dependencies (cycle check), assignments, and Member status update
        t1 = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects/{p_org['id']}/tasks",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"title": "Task 1", "priority": "high", "estimated_hours": 4},
            )
        ).json()
        t2 = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects/{p_org['id']}/tasks",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"title": "Task 2", "priority": "medium", "estimated_hours": 6},
            )
        ).json()

        dep_ok = await client.post(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t2['id']}/dependencies",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"predecessor_id": t1["id"]},
        )
        assert dep_ok.status_code == 200

        dep_cycle = await client.post(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t1['id']}/dependencies",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"predecessor_id": t2["id"]},
        )
        assert dep_cycle.status_code == 422

        # Assign t1 to Member A
        assign_resp = await client.post(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t1['id']}/assignments",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"membership_id": member_membership_id},
        )
        assert assign_resp.status_code == 200

        # Member A can update status of assigned t1, cannot update title, cannot update unassigned t2
        ok_status = await client.patch(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t1['id']}",
            headers={"Authorization": f"Bearer {token_m}"},
            json={"status": "in_progress"},
        )
        assert ok_status.status_code == 200
        bad_title = await client.patch(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t1['id']}",
            headers={"Authorization": f"Bearer {token_m}"},
            json={"title": "Hacked"},
        )
        assert bad_title.status_code == 403
        for field in (
            {"actual_hours": 42},
            {"is_pinned": True},
            {"pinned_start": "2027-01-01T09:00:00Z"},
        ):
            restricted = await client.patch(
                f"/api/v1/orgs/{org_a['id']}/tasks/{t1['id']}",
                headers={"Authorization": f"Bearer {token_m}"},
                json={"status": "in_progress", **field},
            )
            assert restricted.status_code == 403
        bad_unassigned = await client.patch(
            f"/api/v1/orgs/{org_a['id']}/tasks/{t2['id']}",
            headers={"Authorization": f"Bearer {token_m}"},
            json={"status": "done"},
        )
        assert bad_unassigned.status_code == 403

        # 6. Direct PostgreSQL RLS + pooled connection reuse check
        settings = Settings()
        engine = create_async_engine(
            settings.database_url,
            connect_args=settings.db_connect_args,
            pool_size=1,
            max_overflow=0,
        )
        try:
            async with engine.connect() as conn:
                async with conn.begin():
                    await conn.execute(
                        text("SELECT set_config('app.current_org_id', :oid, true)"),
                        {"oid": str(UUID(org_a["id"]))},
                    )
                    privileges = await conn.scalar(
                        text("""
                        SELECT has_table_privilege(current_user,'alembic_version','UPDATE')
                        OR has_table_privilege(current_user,'audit_logs','DELETE')
                        OR has_table_privilege(current_user,'activity_logs','UPDATE')
                    """)
                    )
                    assert privileges is False
                    rows_a = (
                        await conn.execute(text("SELECT id FROM projects"))
                    ).fetchall()
                    assert len(rows_a) >= 2

                # Same pooled connection, no tenant context set -> must return 0 rows!
                async with conn.begin():
                    rows_none = (
                        await conn.execute(text("SELECT id FROM projects"))
                    ).fetchall()
                    assert rows_none == []

                # Same pooled connection, Org B context -> must not see Org A projects!
                async with conn.begin():
                    await conn.execute(
                        text("SELECT set_config('app.current_org_id', :oid, true)"),
                        {"oid": str(UUID(org_b["id"]))},
                    )
                    rows_b = (
                        await conn.execute(
                            text("SELECT id FROM projects WHERE org_id = :oid"),
                            {"oid": str(UUID(org_a["id"]))},
                        )
                    ).fetchall()
                    assert rows_b == []
        finally:
            await engine.dispose()
