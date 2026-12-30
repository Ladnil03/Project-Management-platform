import asyncio
from uuid import UUID

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.db.session import create_session_factory, set_tenant_context
from app.modules.ai.service import AIService
from app.worker import worker


async def _run_job(org_id: UUID, job_id: UUID) -> None:
    settings = Settings()
    engine = create_async_engine(
        settings.database_url,
        connect_args=settings.db_connect_args,
        pool_pre_ping=True,
    )
    factory = create_session_factory(engine)
    try:
        async with factory() as session, session.begin():
            await set_tenant_context(session, org_id)
            service = AIService(session, settings)
            await service.execute_decomposition(org_id, job_id)
    finally:
        await engine.dispose()


@worker.task(name="app.modules.ai.tasks.run_ai_decomposition")  # type: ignore[untyped-decorator]
def run_ai_decomposition(org_id_str: str, job_id_str: str) -> None:
    asyncio.run(_run_job(UUID(org_id_str), UUID(job_id_str)))
