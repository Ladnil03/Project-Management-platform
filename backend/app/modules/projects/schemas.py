from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=5000)
    visibility: Literal["org", "private"] = "org"
    start_date: date | None = None
    target_end_date: date | None = None


class UpdateProjectRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    status: Literal["active", "archived"] | None = None
    visibility: Literal["org", "private"] | None = None
    start_date: date | None = None
    target_end_date: date | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    name: str
    description: str
    status: str
    visibility: str
    start_date: date | None
    target_end_date: date | None
    created_by_id: UUID
    created_at: datetime


class ProjectListResponse(BaseModel):
    items: list[ProjectResponse]
    total: int
    limit: int
    offset: int


class AddProjectMemberRequest(BaseModel):
    membership_id: UUID


class ProjectMemberResponse(BaseModel):
    id: UUID
    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str
    role: str


class ActivityLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    actor_user_id: UUID
    action: str
    entity_type: str
    entity_id: UUID
    details: dict[str, object]
    created_at: datetime
