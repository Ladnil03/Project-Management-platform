from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Path, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import set_tenant_context, set_user_context
from app.modules.orgs.models import Membership


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


def get_current_user_id(request: Request) -> UUID:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise UnauthorizedError()
    token = auth_header.removeprefix("Bearer ").strip()
    if not token:
        raise UnauthorizedError()
    secret = request.app.state.settings.jwt_secret.get_secret_value()
    return decode_access_token(token, secret)


SessionDep = Annotated[AsyncSession, Depends(get_session)]
CurrentUserDep = Annotated[UUID, Depends(get_current_user_id)]


@dataclass(slots=True)
class TenantContext:
    org_id: UUID
    user_id: UUID
    membership_id: UUID
    role: str
    session: AsyncSession


async def get_tenant_context(
    org_id: Annotated[UUID, Path(...)],
    user_id: CurrentUserDep,
    session: SessionDep,
) -> AsyncIterator[TenantContext]:
    async with session.begin():
        await set_user_context(session, user_id)
        result = await session.execute(
            select(Membership).where(
                Membership.org_id == org_id,
                Membership.user_id == user_id,
                Membership.is_active.is_(True),
            )
        )
        membership = result.scalar_one_or_none()
        if membership is None:
            raise ForbiddenError(
                "ORG_ACCESS_DENIED", "Not an active member of this organisation."
            )
        await set_tenant_context(session, org_id)
        yield TenantContext(
            org_id=org_id,
            user_id=user_id,
            membership_id=membership.id,
            role=membership.role,
            session=session,
        )


# Commit before FastAPI sends a success response, including on write failures.
TenantDep = Annotated[TenantContext, Depends(get_tenant_context, scope="function")]


def require_roles(*allowed_roles: str) -> Callable[[TenantDep], TenantContext]:
    def checker(tenant: TenantDep) -> TenantContext:
        if tenant.role not in allowed_roles:
            raise ForbiddenError()
        return tenant

    return checker
