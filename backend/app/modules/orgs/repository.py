from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.orgs.models import Invitation, Membership, Organisation
from app.modules.projects.models import AuditLog


class OrgRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_org_by_slug(self, slug: str) -> Organisation | None:
        result = await self.session.execute(
            select(Organisation).where(Organisation.slug == slug)
        )
        return result.scalar_one_or_none()

    async def create_org(self, name: str, slug: str, timezone: str) -> Organisation:
        org = Organisation(
            name=name.strip(), slug=slug, timezone=timezone.strip() or "UTC"
        )
        self.session.add(org)
        await self.session.flush()
        return org

    async def create_membership(
        self, org_id: UUID, user_id: UUID, role: str
    ) -> Membership:
        membership = Membership(org_id=org_id, user_id=user_id, role=role)
        self.session.add(membership)
        await self.session.flush()
        return membership

    async def list_user_orgs(
        self, user_id: UUID
    ) -> list[tuple[Organisation, Membership]]:
        result = await self.session.execute(
            select(Organisation, Membership)
            .join(Membership, Membership.org_id == Organisation.id)
            .where(Membership.user_id == user_id, Membership.is_active.is_(True))
            .order_by(Organisation.created_at.asc())
        )
        return list(result.tuples().all())

    async def list_org_members(self, org_id: UUID) -> list[tuple[Membership, User]]:
        result = await self.session.execute(
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.org_id == org_id)
            .order_by(Membership.created_at.asc())
        )
        return list(result.tuples().all())

    async def get_membership(
        self, org_id: UUID, membership_id: UUID
    ) -> Membership | None:
        result = await self.session.execute(
            select(Membership).where(
                Membership.org_id == org_id, Membership.id == membership_id
            )
        )
        return result.scalar_one_or_none()

    async def get_membership_by_user(
        self, org_id: UUID, user_id: UUID
    ) -> Membership | None:
        result = await self.session.execute(
            select(Membership).where(
                Membership.org_id == org_id, Membership.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def create_invitation(
        self,
        org_id: UUID,
        email: str,
        role: str,
        token_hash: str,
        invited_by_id: UUID,
        expires_at: datetime,
    ) -> Invitation:
        invite = Invitation(
            org_id=org_id,
            email=email.lower().strip(),
            role=role,
            token_hash=token_hash,
            invited_by_id=invited_by_id,
            expires_at=expires_at,
        )
        self.session.add(invite)
        await self.session.flush()
        return invite

    async def get_invitation_by_hash(self, token_hash: str) -> Invitation | None:
        result = await self.session.execute(
            select(Invitation).where(Invitation.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def add_audit_log(
        self,
        org_id: UUID,
        actor_user_id: UUID,
        action: str,
        target_type: str,
        target_id: UUID,
        details: dict[str, object] | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                org_id=org_id,
                actor_user_id=actor_user_id,
                action=action,
                target_type=target_type,
                target_id=target_id,
                details=details or {},
            )
        )
