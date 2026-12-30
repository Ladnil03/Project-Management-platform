from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import AppError, RateLimitError


async def enforce_auth_rate_limit(request: Request, bucket: str) -> None:
    redis: Redis = request.app.state.redis
    limit: int = request.app.state.settings.auth_rate_limit_per_minute
    client_ip = request.client.host if request.client else "unknown"
    key = f"ratelimit:auth:{bucket}:{client_ip}"
    try:
        async with redis.pipeline(transaction=True) as pipeline:
            pipeline.incr(key)
            pipeline.expire(key, 60, nx=True)
            count, _ = await pipeline.execute()
    except RedisError as exc:
        raise AppError(
            503, "AUTH_UNAVAILABLE", "Authentication temporarily unavailable."
        ) from exc
    if count > limit:
        raise RateLimitError()
