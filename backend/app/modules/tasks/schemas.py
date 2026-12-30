from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

TaskStatus = Literal["todo", "in_progress", "in_review", "done"]
TaskPriority = Literal["low", "medium", "high", "urgent"]


class CreateTaskRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)
    status: TaskStatus = "todo"
    priority: TaskPriority = "medium"
    estimated_hours: float = Field(default=4.0, gt=0, le=1000)
    due_date: date | None = None
    position: int = Field(default=0, ge=0)


class UpdateTaskRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    estimated_hours: float | None = Field(default=None, gt=0, le=1000)
    actual_hours: float | None = Field(default=None, gt=0, le=2000)
    due_date: date | None = None
    is_pinned: bool | None = None
    pinned_start: datetime | None = None
    position: int | None = Field(default=None, ge=0)


class AssigneeSummary(BaseModel):
    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str


class TaskResponse(BaseModel):
    id: UUID
    org_id: UUID
    project_id: UUID
    title: str
    description: str
    status: str
    priority: str
    estimated_hours: float
    actual_hours: float | None = None
    due_date: date | None
    is_pinned: bool = False
    pinned_start: datetime | None = None
    position: int
    created_by_id: UUID
    created_at: datetime
    assignees: list[AssigneeSummary] = []
    predecessor_ids: list[UUID] = []


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int
    limit: int
    offset: int


class AddDependencyRequest(BaseModel):
    predecessor_id: UUID


class AssignTaskRequest(BaseModel):
    membership_id: UUID
