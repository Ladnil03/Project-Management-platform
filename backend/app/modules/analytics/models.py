from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Simulation(Base, TimestampMixin):
    __tablename__ = "simulations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["projects.org_id", "projects.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "base_schedule_id"],
            ["schedules.org_id", "schedules.id"],
            ondelete="SET NULL",
        ),
        CheckConstraint(
            "scenario_type IN ('extra_leave', 'new_urgent_task', 'unavailable_member', 'estimate_override')",
            name="ck_simulations_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'applied', 'discarded')",
            name="ck_simulations_status",
        ),
        Index("ix_simulations_org_project", "org_id", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    base_schedule_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    scenario_type: Mapped[str] = mapped_column(String(40), nullable=False)
    scenario_payload: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    before_summary: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    after_summary: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    created_by_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    applied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class RiskAlert(Base, TimestampMixin):
    __tablename__ = "risk_alerts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["projects.org_id", "projects.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "task_id"],
            ["tasks.org_id", "tasks.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "severity IN ('medium', 'high', 'critical')",
            name="ck_risk_alerts_severity",
        ),
        CheckConstraint(
            "status IN ('open', 'acknowledged')",
            name="ck_risk_alerts_status",
        ),
        Index("ix_risk_alerts_org_project", "org_id", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    task_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
