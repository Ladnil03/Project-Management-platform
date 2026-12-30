from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import RateLimitError


async def enforce_auth_rate_limit(request: Request, bucket: str) -> None:
    redis: Redis = request.app.state.redis
    limit: int = request.app.state.settings.auth_rate_limit_per_minute
    client_ip = request.client.host if request.client else "unknown"
    key = f"ratelimit:auth:{bucket}:{client_ip}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 60)
    except RedisError:
        return
    if count > limit:
        raise RateLimitError()
