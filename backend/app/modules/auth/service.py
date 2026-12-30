from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.auth.models import RefreshToken, User
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = AuthRepository(session)

    async def _issue_tokens(
        self, user: User, previous: RefreshToken | None = None
    ) -> tuple[AuthResponse, str, str]:
        fid = previous.family_id if previous else uuid4()
        raw_refresh = generate_opaque_token()
        csrf_token = generate_opaque_token()
        expires_at = datetime.now(UTC) + timedelta(
            days=self.settings.refresh_token_expire_days
        )
        new_token = await self.repo.create_refresh_token(
            user_id=user.id,
            family_id=fid,
            token_hash=hash_token(raw_refresh),
            expires_at=expires_at,
        )
        if previous is not None:
            previous.replaced_by_id = new_token.id
        access_token = create_access_token(
            user_id=user.id,
            secret=self.settings.jwt_secret.get_secret_value(),
            expires_minutes=self.settings.access_token_expire_minutes,
        )
        return (
            AuthResponse(
                access_token=access_token,
                user=UserResponse.model_validate(user),
            ),
            raw_refresh,
            csrf_token,
        )

    async def register(self, payload: RegisterRequest) -> tuple[AuthResponse, str, str]:
        password_hash = await run_in_threadpool(hash_password, payload.password)
        async with self.session.begin():
            user = await self.repo.create_user(
                email=payload.email,
                password_hash=password_hash,
                full_name=payload.full_name,
                timezone=payload.timezone,
            )
            if user is None:
                raise ConflictError(
                    "EMAIL_EXISTS", "An account with this email already exists."
                )
            return await self._issue_tokens(user)

    async def login(self, payload: LoginRequest) -> tuple[AuthResponse, str, str]:
        async with self.session.begin():
            user = await self.repo.get_user_by_email(payload.email)
            if user is None or not await run_in_threadpool(
                verify_password, user.password_hash, payload.password
            ):
                raise UnauthorizedError(
                    "INVALID_CREDENTIALS", "Invalid email or password."
                )
            return await self._issue_tokens(user)

    async def refresh(self, raw_refresh: str | None) -> tuple[AuthResponse, str, str]:
        if not raw_refresh:
            raise UnauthorizedError("MISSING_REFRESH_TOKEN", "Refresh token missing.")
        now = datetime.now(UTC)
        async with self.session.begin():
            stored = await self.repo.get_refresh_token_by_hash(hash_token(raw_refresh))
            if stored is None:
                raise UnauthorizedError(
                    "INVALID_REFRESH_TOKEN", "Invalid refresh token."
                )
            if stored.revoked_at is not None or stored.replaced_by_id is not None:
                await self.repo.revoke_family(stored.family_id, now)
                denial = UnauthorizedError(
                    "TOKEN_REUSE_DETECTED",
                    "Refresh token reuse detected. Session revoked.",
                )
            elif stored.expires_at <= now:
                stored.revoked_at = now
                denial = UnauthorizedError(
                    "EXPIRED_REFRESH_TOKEN", "Refresh token expired."
                )
            else:
                user = await self.repo.get_user_by_id(stored.user_id)
                if user is None:
                    raise UnauthorizedError("USER_NOT_FOUND", "User no longer exists.")
                result = await self._issue_tokens(user, stored)
                stored.revoked_at = now
                # The old token remains in the database for reuse detection.
                return result
        # Raising inside session.begin() would roll back the revocation.
        raise denial

    async def logout(self, raw_refresh: str | None) -> None:
        if not raw_refresh:
            return
        now = datetime.now(UTC)
        async with self.session.begin():
            stored = await self.repo.get_refresh_token_by_hash(hash_token(raw_refresh))
            if stored is not None:
                await self.repo.revoke_family(stored.family_id, now)

    async def get_me(self, user_id: UUID) -> UserResponse:
        async with self.session.begin():
            user = await self.repo.get_user_by_id(user_id)
            if user is None:
                raise UnauthorizedError("USER_NOT_FOUND", "User not found.")
            return UserResponse.model_validate(user)
