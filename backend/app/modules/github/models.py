from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now


class GitHubInstallation(Base, TimestampMixin):
    __tablename__ = "github_installations"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_gh_installations_org_id_id"),
        CheckConstraint(
            "status IN ('active', 'disconnected')", name="ck_gh_inst_status"
        ),
        Index("ix_gh_installations_org_id", "org_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    installation_id: Mapped[int] = mapped_column(
        BigInteger, unique=True, nullable=False
    )
    account_login: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    connected_by_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    disconnected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class GitHubRepository(Base, TimestampMixin):
    __tablename__ = "github_repositories"
    __table_args__ = (
        UniqueConstraint("org_id", "id", name="uq_gh_repos_org_id_id"),
        UniqueConstraint("org_id", "repo_id", name="uq_gh_repos_org_repo"),
        ForeignKeyConstraint(
            ["org_id", "installation_fk_id"],
            ["github_installations.org_id", "github_installations.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["projects.org_id", "projects.id"],
            ondelete="SET NULL",
        ),
        Index("ix_gh_repos_org_project", "org_id", "project_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    installation_fk_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    project_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True
    )
    repo_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    suggested_skills: Mapped[list[str]] = mapped_column(
        JSONB, default=list, nullable=False
    )


class GitHubEvent(Base):
    __tablename__ = "github_events"
    __table_args__ = (
        UniqueConstraint("org_id", "delivery_id", name="uq_gh_events_org_delivery"),
        ForeignKeyConstraint(
            ["org_id", "installation_fk_id"],
            ["github_installations.org_id", "github_installations.id"],
            ondelete="CASCADE",
        ),
        Index("ix_gh_events_org_processed", "org_id", "processed_at"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    installation_fk_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    delivery_id: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=utc_now,
        nullable=False,
    )


class GitHubItem(Base, TimestampMixin):
    __tablename__ = "github_items"
    __table_args__ = (
        UniqueConstraint(
            "org_id",
            "repository_id",
            "item_type",
            "external_id",
            name="uq_gh_items_external",
        ),
        ForeignKeyConstraint(
            ["org_id", "repository_id"],
            ["github_repositories.org_id", "github_repositories.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "item_type IN ('issue', 'pull_request')", name="ck_gh_items_type"
        ),
        CheckConstraint(
            "state IN ('open', 'closed', 'merged')", name="ck_gh_items_state"
        ),
        Index("ix_gh_items_org_repo", "org_id", "repository_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    org_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    repository_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    item_type: Mapped[str] = mapped_column(String(20), nullable=False)
    external_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cycle_time_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    external_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
