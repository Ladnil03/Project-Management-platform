from typing import Any
from uuid import UUID

from fastapi import FastAPI
from sqlalchemy import text

from app.db.session import set_tenant_context
from app.modules.ai.repository import AIRepository
from app.relay import dispatch


async def deliver(app: FastAPI, org: str, job: str, queue: str) -> dict[str, Any]:
    from app.modules.ai.tasks import execute

    org_id, job_id = UUID(org), UUID(job)
    factory = app.state.session_factory
    async with factory() as session:
        engine = session.bind
        delivered: list[tuple[str, UUID, UUID]] = []
        await dispatch(engine, lambda q, o, j: delivered.append((q, o, j)))
        assert (queue, org_id, job_id) in delivered
        assert await dispatch(engine, lambda *_: None) == 0
        await execute(session, org_id, job_id, app.state.settings)
        await execute(session, org_id, job_id, app.state.settings)
        async with session.begin():
            await set_tenant_context(session, org_id)
            row = await AIRepository(session).get_job(org_id, job_id)
            assert row and row.status == "completed" and row.attempts == 1
            assert not await session.scalar(
                text("SELECT count(*) FROM job_outbox WHERE job_id=:job"),
                {"job": job_id},
            )
            assert row.result_payload is not None
            return row.result_payload
