import hashlib
import hmac
import json
import os
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.core.errors import UnauthorizedError
from app.main import app, lifespan
from app.modules.github.client import MockGitHubClient
from app.modules.github.service import verify_webhook_signature
from tests.job_helpers import deliver


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_webhook_signature_verification() -> None:
    body = b'{"hello":"world"}'
    sig = _sign(body, "my-secret")
    verify_webhook_signature(body, sig, "my-secret")

    with pytest.raises(UnauthorizedError):
        verify_webhook_signature(body, "sha256=bad", "my-secret")

    with pytest.raises(UnauthorizedError):
        verify_webhook_signature(body, None, "my-secret")


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_PG_TESTS") != "1",
    reason="Requires live PostgreSQL + Redis (set RUN_PG_TESTS=1 with isolated test services).",
)
async def test_phase3_github_webhooks_idempotency_and_disconnect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "phase3-webhook-secret"
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", secret)
    monkeypatch.setenv("GITHUB_APP_ID", "test")
    monkeypatch.setenv("GITHUB_PRIVATE_KEY", "test")
    mock_client = MockGitHubClient()
    monkeypatch.setattr(
        "app.modules.github.service.LiveGitHubClient", lambda *_: mock_client
    )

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
                "email": f"gh-a-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "GH Owner A",
            },
        )
        token_a = reg_a.json()["access_token"]
        reg_b = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"gh-b-{suffix}@example.com",
                "password": "Password123!",
                "full_name": "GH Owner B",
            },
        )
        token_b = reg_b.json()["access_token"]

        org_a = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": f"GH Org A {suffix}"},
            )
        ).json()
        org_b = (
            await client.post(
                "/api/v1/orgs",
                headers={"Authorization": f"Bearer {token_b}"},
                json={"name": f"GH Org B {suffix}"},
            )
        ).json()
        proj = (
            await client.post(
                f"/api/v1/orgs/{org_a['id']}/projects",
                headers={"Authorization": f"Bearer {token_a}"},
                json={"name": "GH Project"},
            )
        ).json()

        ext_inst_id = int(uuid4().int % 1_000_000_000)
        ext_repo_id = int(uuid4().int % 1_000_000_000)

        app.state.settings.github_installation_orgs[ext_inst_id] = UUID(org_a["id"])
        mock_client.repos = [
            {"id": ext_repo_id, "full_name": "acme-org/api", "language": "Python"}
        ]
        denied = await client.post(
            f"/api/v1/orgs/{org_b['id']}/github/installations",
            headers={"Authorization": f"Bearer {token_b}"},
            json={"installation_id": ext_inst_id, "account_login": "acme-org"},
        )
        assert denied.status_code == 403
        inst = await client.post(
            f"/api/v1/orgs/{org_a['id']}/github/installations",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "installation_id": ext_inst_id,
                "account_login": "acme-org",
            },
        )
        assert inst.status_code == 201
        inst_uuid = inst.json()["id"]

        repos = (
            await client.get(
                f"/api/v1/orgs/{org_a['id']}/github/repositories",
                headers={"Authorization": f"Bearer {token_a}"},
            )
        ).json()
        assert len(repos) == 1
        repo_uuid = repos[0]["id"]

        # Link repo to project and edit suggested skills
        linked = await client.patch(
            f"/api/v1/orgs/{org_a['id']}/github/repositories/{repo_uuid}",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"project_id": proj["id"], "suggested_skills": ["python", "fastapi"]},
        )
        assert linked.status_code == 200
        assert linked.json()["suggested_skills"] == ["python", "fastapi"]

        # 1. Valid merged PR webhook
        pr_body = json.dumps(
            {
                "installation": {"id": ext_inst_id},
                "repository": {"id": ext_repo_id, "full_name": "acme-org/api"},
                "pull_request": {
                    "id": 9991,
                    "number": 42,
                    "title": "Add RLS tests",
                    "state": "closed",
                    "created_at": "2026-12-20T10:00:00Z",
                    "merged_at": "2026-12-20T14:00:00Z",
                    "updated_at": "2026-12-20T14:00:00Z",
                },
            }
        ).encode()
        delivery_1 = f"deliv-{uuid4()}"
        w1 = await client.post(
            "/api/v1/github/webhooks",
            content=pr_body,
            headers={
                "X-Hub-Signature-256": _sign(pr_body, secret),
                "X-GitHub-Delivery": delivery_1,
                "X-GitHub-Event": "pull_request",
            },
        )
        assert w1.status_code == 200
        assert w1.json()["status"] == "queued"
        await deliver(app, org_a["id"], w1.json()["job_id"], "integrations")

        # 2. Replay exact same delivery -> duplicate, no duplicate items
        w_dup = await client.post(
            "/api/v1/github/webhooks",
            content=pr_body,
            headers={
                "X-Hub-Signature-256": _sign(pr_body, secret),
                "X-GitHub-Delivery": delivery_1,
                "X-GitHub-Event": "pull_request",
            },
        )
        assert w_dup.status_code == 200
        assert w_dup.json()["status"] == "duplicate"

        # 3. Out-of-order older event -> must NOT overwrite merged state
        stale_body = json.dumps(
            {
                "installation": {"id": ext_inst_id},
                "repository": {"id": ext_repo_id, "full_name": "acme-org/api"},
                "pull_request": {
                    "id": 9991,
                    "number": 42,
                    "title": "Add RLS tests",
                    "state": "open",
                    "created_at": "2026-12-20T10:00:00Z",
                    "merged_at": None,
                    "updated_at": "2026-12-20T11:00:00Z",
                },
            }
        ).encode()
        w_stale = await client.post(
            "/api/v1/github/webhooks",
            content=stale_body,
            headers={
                "X-Hub-Signature-256": _sign(stale_body, secret),
                "X-GitHub-Delivery": f"deliv-{uuid4()}",
                "X-GitHub-Event": "pull_request",
            },
        )
        assert w_stale.status_code == 200
        await deliver(app, org_a["id"], w_stale.json()["job_id"], "integrations")

        summary = (
            await client.get(
                f"/api/v1/orgs/{org_a['id']}/github/projects/{proj['id']}/items",
                headers={"Authorization": f"Bearer {token_a}"},
            )
        ).json()
        assert len(summary["items"]) == 1
        assert summary["items"][0]["state"] == "merged"
        assert summary["items"][0]["cycle_time_hours"] == 4.0
        assert summary["avg_cycle_time_hours"] == 4.0

        # 4. Disconnect revokes access & ignores subsequent webhooks
        disc = await client.delete(
            f"/api/v1/orgs/{org_a['id']}/github/installations/{inst_uuid}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert disc.status_code == 200
        assert disc.json()["status"] == "disconnected"

        w_after = await client.post(
            "/api/v1/github/webhooks",
            content=pr_body,
            headers={
                "X-Hub-Signature-256": _sign(pr_body, secret),
                "X-GitHub-Delivery": f"deliv-{uuid4()}",
                "X-GitHub-Event": "pull_request",
            },
        )
        assert w_after.json()["status"] == "ignored"

        # 5. RLS check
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
                        text("SELECT id FROM github_items WHERE org_id = :oid"),
                        {"oid": org_a["id"]},
                    )
                ).fetchall()
                assert rows == []
        finally:
            await engine.dispose()
