from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.auth.schemas import AccountEmail


class CreateOrgRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    timezone: str = Field(default="UTC", max_length=64)


class OrgResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    timezone: str
    role: str
    membership_id: UUID
    created_at: datetime


class MemberResponse(BaseModel):
    membership_id: UUID
    user_id: UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    joined_at: datetime


class CreateInvitationRequest(BaseModel):
    email: AccountEmail
    role: Literal["admin", "manager", "member"] = "member"


class InvitationResponse(BaseModel):
    id: UUID
    org_id: UUID
    email: str
    role: str
    expires_at: datetime
    invite_token: str


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=10, max_length=128)


class UpdateMemberRequest(BaseModel):
    role: Literal["admin", "manager", "member"] | None = None
    is_active: bool | None = None
