from fastapi import APIRouter, Request, Response

from app.core.csrf import verify_csrf
from app.core.deps import CurrentUserDep, SessionDep
from app.core.rate_limit import enforce_auth_rate_limit
from app.modules.auth.schemas import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response, request: Request, raw_refresh: str, csrf_token: str
) -> None:
    settings = request.app.state.settings
    max_age = settings.refresh_token_expire_days * 86400
    response.set_cookie(
        key="refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/v1/auth",
        max_age=max_age,
    )
    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=max_age,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("refresh_token", path="/api/v1/auth")
    response.delete_cookie("csrf_token", path="/")


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> AuthResponse:
    await enforce_auth_rate_limit(request, "register")
    service = AuthService(session, request.app.state.settings)
    auth_resp, raw_refresh, csrf_token = await service.register(payload)
    _set_auth_cookies(response, request, raw_refresh, csrf_token)
    return auth_resp


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> AuthResponse:
    await enforce_auth_rate_limit(request, "login")
    service = AuthService(session, request.app.state.settings)
    auth_resp, raw_refresh, csrf_token = await service.login(payload)
    _set_auth_cookies(response, request, raw_refresh, csrf_token)
    return auth_resp


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    session: SessionDep,
) -> AuthResponse:
    verify_csrf(request)
    await enforce_auth_rate_limit(request, "refresh")
    service = AuthService(session, request.app.state.settings)
    raw_refresh = request.cookies.get("refresh_token")
    try:
        auth_resp, new_refresh, new_csrf = await service.refresh(raw_refresh)
    except Exception:
        _clear_auth_cookies(response)
        raise
    _set_auth_cookies(response, request, new_refresh, new_csrf)
    return auth_resp


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    session: SessionDep,
) -> dict[str, str]:
    verify_csrf(request)
    service = AuthService(session, request.app.state.settings)
    await service.logout(request.cookies.get("refresh_token"))
    _clear_auth_cookies(response)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
async def me(
    request: Request,
    user_id: CurrentUserDep,
    session: SessionDep,
) -> UserResponse:
    service = AuthService(session, request.app.state.settings)
    return await service.get_me(user_id)
