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
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import HttpSettings, Settings
from app.core.errors import AppError
from app.db.session import create_session_factory
from app.events import notify
from app.events import router as events_router
from app.modules.ai.router import router as ai_router
from app.modules.allocation.router import router as allocation_router
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.router import clear_auth_cookies
from app.modules.auth.router import router as auth_router
from app.modules.github.router import router as github_router
from app.modules.jobs import router as jobs_router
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

    async def probe_database() -> None:
        async with engine.connect() as conn:
            safe_role = await conn.scalar(
                text("""
                SELECT NOT (rolsuper OR rolbypassrls) AND '[1]'::vector IS NOT NULL
                AND row_security_active('public.projects')
                AND row_security_active('public.memberships')
                FROM pg_roles WHERE rolname = current_user
            """)
            )
            if not safe_role:
                raise SQLAlchemyError("Tenant isolation is unavailable.")

    async def probe() -> None:
        # The managed database and Redis can both be cold on the first request.
        await asyncio.gather(probe_database(), cache.ping())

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
    allow_origins=HttpSettings().cors_origins,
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
    response = failure(request, exc.status_code, exc.code, exc.message, exc.details)
    if request.url.path == "/api/v1/auth/refresh" and exc.status_code == 401:
        clear_auth_cookies(response)
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # FastAPI's default response can include the rejected password or other input.
    fields = [{"loc": e["loc"], "type": e["type"]} for e in exc.errors()]
    return failure(
        request, 422, "VALIDATION_ERROR", "Invalid request.", {"fields": fields}
    )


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
    org_id = request.path_params.get("org_id")
    if (
        org_id
        and request.method in ("POST", "PATCH", "DELETE", "PUT")
        and 200 <= response.status_code < 300
    ):
        await notify(request.app.state.redis, org_id)
    duration_ms = round((monotonic() - start) * 1000, 2)
    if hasattr(request.app.state, "latencies"):
        request.app.state.latencies.append(duration_ms)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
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
        async with asyncio.timeout(15):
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


app.include_router(events_router)
app.include_router(jobs_router)
app.include_router(auth_router)
app.include_router(orgs_router)
app.include_router(projects_router)
app.include_router(tasks_router)
app.include_router(ai_router)
app.include_router(allocation_router)
app.include_router(scheduling_router)
app.include_router(github_router)
app.include_router(analytics_router)
