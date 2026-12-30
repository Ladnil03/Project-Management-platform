import asyncio
import json
import logging
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from time import monotonic
from uuid import uuid4

import sentry_sdk
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.core.errors import AppError
from app.db.session import create_session_factory
from app.modules.ai.router import router as ai_router
from app.modules.allocation.router import router as allocation_router
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.router import router as auth_router
from app.modules.github.router import router as github_router
from app.modules.orgs.router import router as orgs_router
from app.modules.projects.router import router as projects_router
from app.modules.scheduling.router import router as scheduling_router
from app.modules.tasks.router import router as tasks_router

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    if settings.sentry_dsn:
        sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.1)
    engine = create_async_engine(
        settings.database_url,
        connect_args=settings.db_connect_args,
        pool_pre_ping=True,
    )
    cache = Redis.from_url(settings.redis_url.get_secret_value())

    async def probe() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT '[1]'::vector"))
        await cache.ping()

    app.state.settings = settings
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = cache
    app.state.latencies = deque(maxlen=1000)
    app.state.probe = probe
    try:
        yield
    finally:
        await cache.aclose()
        await engine.dispose()


app = FastAPI(title="Project Management", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def failure(
    request: Request,
    status: int,
    code: str,
    message: str,
    details: dict[str, object] | None = None,
) -> JSONResponse:
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
                "request_id": getattr(request.state, "request_id", ""),
            }
        },
        status_code=status,
    )


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return failure(request, exc.status_code, exc.code, exc.message, exc.details)


@app.middleware("http")
async def trace(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = monotonic()
    request.state.request_id = str(uuid4())
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - top-level middleware must return redacted JSON envelope
        logger.error(
            json.dumps(
                {
                    "request_id": request.state.request_id,
                    "exception": type(exc).__name__,
                }
            )
        )
        response = failure(request, 500, "INTERNAL_ERROR", "Unexpected server error.")
    duration_ms = round((monotonic() - start) * 1000, 2)
    if hasattr(request.app.state, "latencies"):
        request.app.state.latencies.append(duration_ms)
    response.headers["X-Request-ID"] = request.state.request_id
    logger.info(
        json.dumps(
            {
                "request_id": request.state.request_id,
                "route": getattr(request.scope.get("route"), "path", "unknown"),
                "status": response.status_code,
                "duration_ms": duration_ms,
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
        async with asyncio.timeout(8):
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


app.include_router(auth_router)
app.include_router(orgs_router)
app.include_router(projects_router)
app.include_router(tasks_router)
app.include_router(ai_router)
app.include_router(allocation_router)
app.include_router(scheduling_router)
app.include_router(github_router)
app.include_router(analytics_router)
