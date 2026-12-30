import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.core.security import generate_opaque_token, hash_token
from app.db.session import (
    set_invite_lookup_context,
    set_tenant_context,
    set_user_context,
)
from app.modules.auth.repository import AuthRepository
from app.modules.orgs.repository import OrgRepository
from app.modules.orgs.schemas import (
    CreateInvitationRequest,
    CreateOrgRequest,
    InvitationResponse,
    MemberResponse,
    OrgResponse,
    UpdateMemberRequest,
)


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return f"{base[:60]}-{uuid4().hex[:6]}"


class OrgService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = OrgRepository(session)
        self.auth_repo = AuthRepository(session)

    async def create_org(self, user_id: UUID, payload: CreateOrgRequest) -> OrgResponse:
        async with self.session.begin():
            org = await self.repo.create_org(
                name=payload.name,
                slug=_slugify(payload.name),
                timezone=payload.timezone,
            )
            await set_tenant_context(self.session, org.id)
            membership = await self.repo.create_membership(org.id, user_id, "owner")
            await self.repo.add_audit_log(
                org_id=org.id,
                actor_user_id=user_id,
                action="org.created",
                target_type="organisation",
                target_id=org.id,
                details={"name": org.name},
            )
            return OrgResponse(
                id=org.id,
                name=org.name,
                slug=org.slug,
                timezone=org.timezone,
                role=membership.role,
                membership_id=membership.id,
                created_at=org.created_at,
            )

    async def list_user_orgs(self, user_id: UUID) -> list[OrgResponse]:
        async with self.session.begin():
            await set_user_context(self.session, user_id)
            rows = await self.repo.list_user_orgs(user_id)
            return [
                OrgResponse(
                    id=org.id,
                    name=org.name,
                    slug=org.slug,
                    timezone=org.timezone,
                    role=membership.role,
                    membership_id=membership.id,
                    created_at=org.created_at,
                )
                for org, membership in rows
            ]

    async def list_members(self, org_id: UUID) -> list[MemberResponse]:
        rows = await self.repo.list_org_members(org_id)
        return [
            MemberResponse(
                membership_id=m.id,
                user_id=u.id,
                email=u.email,
                full_name=u.full_name,
                role=m.role,
                is_active=m.is_active,
                joined_at=m.created_at,
            )
            for m, u in rows
        ]

    async def create_invitation(
        self,
        org_id: UUID,
        actor_user_id: UUID,
        actor_role: str,
        payload: CreateInvitationRequest,
    ) -> InvitationResponse:
        if payload.role == "admin" and actor_role != "owner":
            raise ForbiddenError("FORBIDDEN", "Only an owner can invite an admin.")
        raw_token = generate_opaque_token()
        expires_at = datetime.now(UTC) + timedelta(days=7)
        invite = await self.repo.create_invitation(
            org_id=org_id,
            email=payload.email,
            role=payload.role,
            token_hash=hash_token(raw_token),
            invited_by_id=actor_user_id,
            expires_at=expires_at,
        )
        await self.repo.add_audit_log(
            org_id=org_id,
            actor_user_id=actor_user_id,
            action="member.invited",
            target_type="invitation",
            target_id=invite.id,
            details={"email": invite.email, "role": invite.role},
        )
        return InvitationResponse(
            id=invite.id,
            org_id=invite.org_id,
            email=invite.email,
            role=invite.role,
            expires_at=invite.expires_at,
            invite_token=raw_token,
        )

    async def accept_invitation(self, user_id: UUID, raw_token: str) -> OrgResponse:
        token_h = hash_token(raw_token)
        now = datetime.now(UTC)
        async with self.session.begin():
            user = await self.auth_repo.get_user_by_id(user_id)
            if user is None:
                raise NotFoundError("USER_NOT_FOUND", "User not found.")
            await set_invite_lookup_context(self.session, token_h)
            invite = await self.repo.get_invitation_by_hash(token_h)
            if invite is None:
                raise NotFoundError("INVITATION_NOT_FOUND", "Invitation not found.")
            if invite.accepted_at is not None:
                raise ConflictError("INVITATION_USED", "Invitation already accepted.")
            if invite.expires_at <= now:
                raise ValidationAppError(
                    "INVITATION_EXPIRED", "Invitation has expired."
                )
            if invite.email.lower() != user.email.lower():
                raise ForbiddenError(
                    "INVITATION_EMAIL_MISMATCH",
                    "This invitation was issued to a different email address.",
                )

            await set_tenant_context(self.session, invite.org_id)
            existing = await self.repo.get_membership_by_user(invite.org_id, user_id)
            if existing is not None:
                raise ConflictError(
                    "ALREADY_MEMBER", "You are already a member of this organisation."
                )

            membership = await self.repo.create_membership(
                invite.org_id, user_id, invite.role
            )
            invite.accepted_at = now
            await self.repo.add_audit_log(
                org_id=invite.org_id,
                actor_user_id=user_id,
                action="member.joined",
                target_type="membership",
                target_id=membership.id,
                details={"role": membership.role},
            )
            await set_user_context(self.session, user_id)
            orgs = await self.repo.list_user_orgs(user_id)
            for org, m in orgs:
                if org.id == invite.org_id:
                    return OrgResponse(
                        id=org.id,
                        name=org.name,
                        slug=org.slug,
                        timezone=org.timezone,
                        role=m.role,
                        membership_id=m.id,
                        created_at=org.created_at,
                    )
            raise NotFoundError("ORG_NOT_FOUND", "Organisation not found.")

    async def update_member(
        self,
        org_id: UUID,
        actor_user_id: UUID,
        actor_role: str,
        membership_id: UUID,
        payload: UpdateMemberRequest,
    ) -> MemberResponse:
        target = await self.repo.get_membership(org_id, membership_id)
        if target is None:
            raise NotFoundError("MEMBER_NOT_FOUND", "Member not found.")
        if target.role == "owner":
            raise ForbiddenError(
                "FORBIDDEN", "Owner membership cannot be modified here."
            )
        if (
            target.role == "admin" or payload.role == "admin"
        ) and actor_role != "owner":
            raise ForbiddenError("FORBIDDEN", "Only an owner can manage admins.")

        if payload.role is not None:
            target.role = payload.role
        if payload.is_active is not None:
            target.is_active = payload.is_active

        await self.repo.add_audit_log(
            org_id=org_id,
            actor_user_id=actor_user_id,
            action="member.updated",
            target_type="membership",
            target_id=target.id,
            details={"role": target.role, "is_active": target.is_active},
        )
        user = await self.auth_repo.get_user_by_id(target.user_id)
        assert user is not None
        return MemberResponse(
            membership_id=target.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=target.role,
            is_active=target.is_active,
            joined_at=target.created_at,
        )
