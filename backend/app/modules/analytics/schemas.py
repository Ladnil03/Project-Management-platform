from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

ScenarioType = Literal[
    "extra_leave",
    "new_urgent_task",
    "unavailable_member",
    "estimate_override",
]


class SimulateRequest(BaseModel):
    scenario_type: ScenarioType
    membership_id: UUID | None = None
    leave_start: date | None = None
    leave_end: date | None = None
    task_id: UUID | None = None
    new_estimated_hours: float | None = Field(default=None, gt=0, le=1000)
    new_task_title: str | None = Field(default=None, min_length=2, max_length=200)
    new_task_hours: float | None = Field(default=None, gt=0, le=1000)
    horizon_start: date | None = Field(default=None, le=date(9998, 12, 31))

    @model_validator(mode="after")
    def validate_leave(self) -> "SimulateRequest":
        if self.scenario_type == "extra_leave" and (
            not self.leave_start
            or not self.leave_end
            or not 0 <= (self.leave_end - self.leave_start).days <= 365
            or self.leave_end == date.max
        ):
            raise ValueError("Select a valid leave period of up to 366 days.")
        return self


class SimulationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    scenario_type: str
    status: str
    before_summary: dict[str, object]
    after_summary: dict[str, object]
    created_at: datetime
    applied_at: datetime | None


class RiskAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    task_id: UUID | None
    severity: str
    message: str
    status: str
    created_at: datetime


class OrgAnalyticsResponse(BaseModel):
    recommendation_acceptance_rate: float | None
    total_recommendation_decisions: int
    mean_estimate_error_pct: float | None
    completed_tasks_with_actuals: int
    api_p95_latency_ms: float
    open_risk_alerts: int
