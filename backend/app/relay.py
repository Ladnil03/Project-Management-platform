"""Publish committed outbox rows. Run separately with python -m app.relay."""

import asyncio
import logging
from collections.abc import Callable
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import Settings

log = logging.getLogger("pm.relay")

QUEUES = {
    "ai_decompose": "ai",
    "generate": "scheduling",
    "simulate": "scheduling",
    "apply": "scheduling",
    "github_event": "integrations",
}


def publish(queue: str, org_id: UUID, job_id: UUID) -> None:
    from app.worker import worker

    worker.send_task(
        "pm.execute", args=[str(org_id), str(job_id)], queue=queue, retry=False
    )


async def dispatch(
    engine: AsyncEngine, send: Callable[[str, UUID, UUID], None] = publish
) -> int:
    # Commit the lease before broker I/O. A crash or lost message becomes retryable.
    async with engine.begin() as conn:
        await conn.execute(text("SET LOCAL app.job_relay = 'on'"))
        rows = (
            await conn.execute(
                text("""
            WITH due AS (
                SELECT job_id FROM job_outbox WHERE available_at<=now()
                ORDER BY available_at,job_id LIMIT 16 FOR UPDATE SKIP LOCKED
            )
            UPDATE job_outbox o SET available_at=now()+interval '5 minutes', deliveries=deliveries+1
            FROM due WHERE o.job_id=due.job_id
            RETURNING o.job_id,o.org_id,o.job_type,o.deliveries
        """)
            )
        ).all()
    for job_id, org_id, kind, attempt in rows:
        try:
            await asyncio.to_thread(send, QUEUES[kind], org_id, job_id)
            log.info("published job=%s kind=%s delivery=%d", job_id, kind, attempt)
        except Exception as exc:  # noqa: BLE001 - isolate broker failures per delivery
            log.warning("publish failed job=%s error=%s", job_id, type(exc).__name__)
            async with engine.begin() as conn:
                await conn.execute(
                    text("SELECT set_config('app.current_org_id',:org,true)"),
                    {"org": str(org_id)},
                )
                await conn.execute(
                    text("""UPDATE job_outbox SET available_at=now()+make_interval(secs=>:delay)
                    WHERE job_id=:job AND deliveries=:attempt"""),
                    {"delay": 2 ** min(attempt, 6), "job": job_id, "attempt": attempt},
                )
    return len(rows)


async def main() -> None:
    settings = Settings()
    engine = create_async_engine(
        settings.database_url, connect_args=settings.db_connect_args, pool_pre_ping=True
    )
    try:
        while True:
            try:
                if await dispatch(engine) < 16:
                    await asyncio.sleep(2)
            except Exception as exc:  # noqa: BLE001 - keep relay alive across transient DB failures
                log.error("relay unavailable error=%s", type(exc).__name__)
                await asyncio.sleep(5)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
