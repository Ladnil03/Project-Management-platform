from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

SkillName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


class SkillCreateRequest(BaseModel):
    name: SkillName


class SkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class SetUserSkillsRequest(BaseModel):
    skills: list[SkillName] = Field(max_length=30)


class SetTaskSkillsRequest(BaseModel):
    skills: list[SkillName] = Field(max_length=20)


class AvailabilityDayItem(BaseModel):
    weekday: int = Field(ge=0, le=6)
    hours_per_day: float = Field(ge=0, le=24)


class SetAvailabilityRequest(BaseModel):
    days: list[AvailabilityDayItem] = Field(min_length=1, max_length=7)

    @model_validator(mode="after")
    def unique_weekdays(self) -> "SetAvailabilityRequest":
        if len({d.weekday for d in self.days}) != len(self.days):
            raise ValueError("Each weekday can only be specified once.")
        return self


class CreateLeaveRequest(BaseModel):
    start_date: date
    end_date: date
    reason: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def validate_dates(self) -> "CreateLeaveRequest":
        if (
            not 0 <= (self.end_date - self.start_date).days <= 365
            or self.end_date == date.max
        ):
            raise ValueError("Select a valid leave period of up to 366 days.")
        return self


class UpdateLeaveStatusRequest(BaseModel):
    status: Literal["approved", "rejected"]


class LeaveResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    membership_id: UUID
    start_date: date
    end_date: date
    status: str
    reason: str
    created_at: datetime


class AllocationWeightsSchema(BaseModel):
    w_skill: float = Field(ge=0, le=1)
    w_availability: float = Field(ge=0, le=1)
    w_performance: float = Field(ge=0, le=1)
    w_priority: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_sum(self) -> "AllocationWeightsSchema":
        total = (
            self.w_skill + self.w_availability + self.w_performance + self.w_priority
        )
        if abs(total - 1.0) > 1e-4:
            raise ValueError("Allocation weights must sum to 1.0.")
        return self


class RecommendRequest(BaseModel):
    window_start: date | None = None
    window_end: date | None = None

    @model_validator(mode="after")
    def validate_window(self) -> "RecommendRequest":
        if (
            self.window_start is not None
            and self.window_end is not None
            and self.window_end < self.window_start
        ):
            raise ValueError("window_end must be >= window_start.")
        return self


class RecommendationCandidateResponse(BaseModel):
    id: UUID
    task_id: UUID
    membership_id: UUID
    full_name: str
    email: str
    rank: int
    total_score: float
    breakdown: dict[str, object]
    explanation: str
    warnings: list[str]


class DecideRecommendationRequest(BaseModel):
    decision: Literal["accepted", "overridden"]
    chosen_membership_id: UUID | None = None
    reason: str = Field(default="", max_length=1000)
    window_start: date | None = None
    window_end: date | None = None
