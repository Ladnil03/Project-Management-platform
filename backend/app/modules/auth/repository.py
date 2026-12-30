from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import RefreshToken, User


class AuthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_user_by_email(self, email: str) -> User | None:
        result = await self.session.execute(
            select(User).where(User.email == email.lower().strip())
        )
        return result.scalar_one_or_none()

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def create_user(
        self, email: str, password_hash: str, full_name: str, timezone: str
    ) -> User | None:
        stmt = insert(User).values(
            email=email.lower().strip(),
            password_hash=password_hash,
            full_name=full_name.strip(),
            timezone=timezone.strip() or "UTC",
        )
        return await self.session.scalar(
            stmt.on_conflict_do_nothing(index_elements=[User.email]).returning(User)
        )

    async def create_refresh_token(
        self,
        user_id: UUID,
        family_id: UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        token = RefreshToken(
            user_id=user_id,
            family_id=family_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.session.add(token)
        await self.session.flush()
        return token

    async def get_refresh_token_by_hash(self, token_hash: str) -> RefreshToken | None:
        # Serialize rotation and logout for every token in the same family,
        # including a replay racing a refresh of a more recent token.
        await self.session.execute(
            select(User.id)
            .where(
                User.id
                == select(RefreshToken.user_id)
                .where(RefreshToken.token_hash == token_hash)
                .scalar_subquery()
            )
            .with_for_update()
        )
        result = await self.session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def revoke_family(self, family_id: UUID, revoked_at: datetime) -> None:
        await self.session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
