import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    cache = Redis.from_url(settings.redis_url.get_secret_value())

    async def probe() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT '[1]'::vector"))
        await cache.ping()

    app.state.probe = probe
    try:
        yield
    finally:
        await cache.aclose()
        await engine.dispose()


app = FastAPI(title="Project Management", lifespan=lifespan)


def failure(request: Request, status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "details": {},
                "request_id": request.state.request_id,
            }
        },
        status_code=status,
    )


@app.middleware("http")
async def trace(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = monotonic()
    request.state.request_id = str(uuid4())
    try:
        response = await call_next(request)
    except (RuntimeError, ValueError, TypeError) as exc:
        logger.error(
            json.dumps(
                {
                    "request_id": request.state.request_id,
                    "exception": type(exc).__name__,
                }
            )
        )
        response = failure(request, 500, "INTERNAL_ERROR", "Unexpected server error.")
    response.headers["X-Request-ID"] = request.state.request_id
    logger.info(
        json.dumps(
            {
                "request_id": request.state.request_id,
                "route": getattr(request.scope.get("route"), "path", "unknown"),
                "status": response.status_code,
                "duration_ms": round((monotonic() - start) * 1000, 2),
            }
        )
    )
    return response


@app.get("/api/v1/health/live")
async def live() -> dict[str, str]:
    return {"status": "alive"}


@app.get(
    "/api/v1/health/ready", responses={503: {"description": "Dependency unavailable"}}
)
async def ready(request: Request) -> Response:
    try:
        async with asyncio.timeout(3):
            await request.app.state.probe()
    except (OSError, RedisError, SQLAlchemyError) as exc:
        logger.warning(
            json.dumps(
                {
                    "request_id": request.state.request_id,
                    "exception": type(exc).__name__,
                }
            )
        )
        return failure(request, 503, "NOT_READY", "A required service is unavailable.")
    return JSONResponse({"status": "ready"})
