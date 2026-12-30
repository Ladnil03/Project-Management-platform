from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def set_tenant_context(session: AsyncSession, org_id: UUID) -> None:
    """Bind PostgreSQL transaction-local tenant context for RLS."""
    await session.execute(
        text("SELECT set_config('app.current_org_id', :org_id, true)"),
        {"org_id": str(org_id)},
    )


async def set_user_context(session: AsyncSession, user_id: UUID) -> None:
    """Bind PostgreSQL transaction-local user context for bootstrap membership lookup."""
    await session.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


async def set_invite_lookup_context(session: AsyncSession, token_hash: str) -> None:
    """Bind PostgreSQL transaction-local invite hash for token-based acceptance."""
    await session.execute(
        text("SELECT set_config('app.invite_token_hash', :token_hash, true)"),
        {"token_hash": token_hash},
    )


async def set_github_installation_context(
    session: AsyncSession, installation_id: int
) -> None:
    """Bind PostgreSQL transaction-local GitHub installation ID for webhook routing."""
    await session.execute(
        text("SELECT set_config('app.github_installation_id', :iid, true)"),
        {"iid": str(installation_id)},
    )
