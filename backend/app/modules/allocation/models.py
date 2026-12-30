from datetime import date, datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now


class Skill(Base, TimestampMixin):
    __tablename__ = "skills"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_skills_org_id_id"),
        UniqueConstraint("org_id", "name", name="uq_skills_org_name"),
        Index("ix_skills_org_id", "org_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)


class UserSkill(Base, TimestampMixin):
    __tablename__ = "user_skills"
    __table_args__ = (
        UniqueConstraint(
            "org_id", "membership_id", "skill_id", name="uq_user_skills_pair"
        ),
        ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "skill_id"],
            ["skills.org_id", "skills.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("proficiency BETWEEN 1 AND 5", name="ck_user_skills_prof"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    membership_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    skill_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    proficiency: Mapped[int] = mapped_column(Integer, default=3, nullable=False)


class TaskSkill(Base, TimestampMixin):
    __tablename__ = "task_skills"
    __table_args__ = (
        UniqueConstraint("org_id", "task_id", "skill_id", name="uq_task_skills_pair"),
        ForeignKeyConstraint(
            ["org_id", "task_id"],
            ["tasks.org_id", "tasks.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "skill_id"],
            ["skills.org_id", "skills.id"],
            ondelete="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    skill_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)


class Availability(Base, TimestampMixin):
    __tablename__ = "availability"
    __table_args__ = (
        UniqueConstraint(
            "org_id", "membership_id", "weekday", name="uq_availability_day"
        ),
        ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_availability_weekday"),
        CheckConstraint(
            "hours_per_day >= 0 AND hours_per_day <= 24",
            name="ck_availability_hours",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    membership_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    hours_per_day: Mapped[float] = mapped_column(Float, nullable=False)


class Leave(Base, TimestampMixin):
    __tablename__ = "leaves"
    __table_args__ = (
        ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("end_date >= start_date", name="ck_leaves_dates"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="ck_leaves_status"
        ),
        Index("ix_leaves_org_membership", "org_id", "membership_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    membership_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="approved", nullable=False)
    reason: Mapped[str] = mapped_column(String(300), default="", nullable=False)


class AllocationWeights(Base, TimestampMixin):
    __tablename__ = "allocation_weights"
    __table_args__ = (
        CheckConstraint("w_skill >= 0", name="ck_weights_skill_nonneg"),
        CheckConstraint("w_availability >= 0", name="ck_weights_avail_nonneg"),
        CheckConstraint("w_performance >= 0", name="ck_weights_perf_nonneg"),
        CheckConstraint("w_priority >= 0", name="ck_weights_prio_nonneg"),
    )

    org_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    w_skill: Mapped[float] = mapped_column(Float, default=0.40, nullable=False)
    w_availability: Mapped[float] = mapped_column(Float, default=0.30, nullable=False)
    w_performance: Mapped[float] = mapped_column(Float, default=0.20, nullable=False)
    w_priority: Mapped[float] = mapped_column(Float, default=0.10, nullable=False)


class Recommendation(Base, TimestampMixin):
    __tablename__ = "recommendations"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_recommendations_org_id_id"),
        ForeignKeyConstraint(
            ["org_id", "task_id"],
            ["tasks.org_id", "tasks.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        Index("ix_recommendations_org_task", "org_id", "task_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    task_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    membership_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    breakdown: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)


class RecommendationDecision(Base):
    __tablename__ = "recommendation_decisions"
    __table_args__ = (
        UniqueConstraint("org_id", "recommendation_id", name="uq_rec_decision_rec_id"),
        ForeignKeyConstraint(
            ["org_id", "recommendation_id"],
            ["recommendations.org_id", "recommendations.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "chosen_membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "decision IN ('accepted', 'overridden')", name="ck_rec_decision_type"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    recommendation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    chosen_membership_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    decided_by_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=utc_now,
        nullable=False,
    )
