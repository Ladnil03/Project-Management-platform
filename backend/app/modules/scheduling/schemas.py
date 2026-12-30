from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class GenerateScheduleRequest(BaseModel):
    horizon_start: date | None = Field(default=None, le=date(9998, 12, 31))
    horizon_days: int = Field(default=90, ge=7, le=365)
    time_limit_seconds: float = Field(default=10.0, gt=0.1, le=60.0)


class ScheduleEntryResponse(BaseModel):
    id: UUID
    task_id: UUID
    task_title: str
    membership_id: UUID
    assignee_name: str
    start_at: datetime
    end_at: datetime
    lateness_hours: int


class ScheduleResponse(BaseModel):
    id: UUID
    org_id: UUID
    project_id: UUID
    version: int
    status: str
    solver_status: str
    objective_value: float
    warnings: list[str]
    created_at: datetime
    approved_at: datetime | None
    entries: list[ScheduleEntryResponse] = []
