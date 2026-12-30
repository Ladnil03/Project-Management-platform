from collections import defaultdict, deque
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

TaskPriority = Literal["low", "medium", "high", "urgent"]


class DraftTaskItem(BaseModel):
    temp_id: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)
    acceptance_criteria: list[str] = Field(default_factory=list)
    estimated_hours: float = Field(gt=0, le=1000)
    required_skills: list[str] = Field(default_factory=list)
    priority: TaskPriority = "medium"
    dependencies: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)


class DecompositionOutput(BaseModel):
    tasks: list[DraftTaskItem] = Field(min_length=1, max_length=50)
    summary_assumptions: list[str] = Field(default_factory=list)
    summary_questions: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dependency_dag(self) -> "DecompositionOutput":
        ids = [t.temp_id for t in self.tasks]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate temp_id found in generated tasks.")
        id_set = set(ids)
        adj: dict[str, list[str]] = defaultdict(list)
        in_degree: dict[str, int] = {tid: 0 for tid in ids}
        for task in self.tasks:
            if len(task.dependencies) != len(set(task.dependencies)):
                raise ValueError("Duplicate dependencies are not allowed.")
            for dep in task.dependencies:
                if dep == task.temp_id:
                    raise ValueError(f"Task {task.temp_id} cannot depend on itself.")
                if dep not in id_set:
                    raise ValueError(
                        f"Task {task.temp_id} references unknown dependency {dep}."
                    )
                adj[dep].append(task.temp_id)
                in_degree[task.temp_id] += 1

        queue: deque[str] = deque(tid for tid, deg in in_degree.items() if deg == 0)
        visited = 0
        while queue:
            cur = queue.popleft()
            visited += 1
            for nxt in adj[cur]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)
        if visited != len(ids):
            raise ValueError("Dependency cycle detected in generated tasks.")
        return self


class DecomposeRequest(BaseModel):
    requirement_text: str = Field(min_length=10, max_length=10000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class ApproveDraftsRequest(BaseModel):
    tasks: list[DraftTaskItem] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def validate_dag(self) -> "ApproveDraftsRequest":
        DecompositionOutput(tasks=self.tasks)
        return self


class JobStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    project_id: UUID | None
    job_type: str
    status: str
    result_payload: dict[str, object] | None
    error_message: str | None
    attempts: int
    created_at: datetime
    completed_at: datetime | None
