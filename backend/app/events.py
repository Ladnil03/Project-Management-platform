"""Send invalidation signals only. Every data read goes through normal authorization."""

import asyncio
from collections.abc import AsyncIterator
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.deps import TenantDep

router = APIRouter()


async def notify(cache: Redis, org_id: UUID) -> None:
    try:
        async with asyncio.timeout(1):
            await cache.publish(f"pm:changes:{org_id}", "refresh")
    except (RedisError, OSError):
        # A notification outage cannot undo a committed write.
        pass


@router.get("/api/v1/orgs/{org_id}/events")
async def events(request: Request, tenant: TenantDep) -> StreamingResponse:
    cache: Redis = request.app.state.redis
    channel = f"pm:changes:{tenant.org_id}"

    async def stream() -> AsyncIterator[str]:
        # Reconnect periodically to revalidate membership and the bearer token.
        until = monotonic() + 60
        try:
            async with cache.pubsub() as pubsub:
                await pubsub.subscribe(channel)
                yield "data: refresh\n\n"
                while monotonic() < until:
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=12
                    )
                    yield "data: refresh\n\n" if message else ": heartbeat\n\n"
        except (RedisError, OSError):
            return

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )
