from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConnectInstallationRequest(BaseModel):
    installation_id: int = Field(gt=0)
    account_login: str = Field(min_length=1, max_length=120)
    initial_repos: list[dict[str, object]] = Field(default_factory=list)


class InstallationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    installation_id: int
    account_login: str
    status: str
    disconnected_at: datetime | None
    created_at: datetime


class UpdateRepositoryRequest(BaseModel):
    project_id: UUID | None = None
    is_selected: bool | None = None
    suggested_skills: list[str] | None = None


class RepositoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    installation_fk_id: UUID
    project_id: UUID | None
    repo_id: int
    full_name: str
    is_selected: bool
    suggested_skills: list[str]


class GitHubItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    repository_id: UUID
    item_type: str
    external_id: int
    number: int
    title: str
    state: str
    opened_at: datetime
    closed_at: datetime | None
    cycle_time_hours: float | None
    external_updated_at: datetime


class ProjectGitHubSummaryResponse(BaseModel):
    items: list[GitHubItemResponse]
    avg_cycle_time_hours: float | None
    suggested_skills: list[str]
