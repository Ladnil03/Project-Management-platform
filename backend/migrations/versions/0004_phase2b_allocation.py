"""Phase 2B smart allocation tables, pgvector embeddings, and RLS policies."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"

TENANT_TABLES = (
    "skills",
    "user_skills",
    "task_skills",
    "availability",
    "leaves",
    "allocation_weights",
    "recommendations",
    "recommendation_decisions",
)


def upgrade() -> None:
    op.add_column("tasks", sa.Column("actual_hours", sa.Float, nullable=True))
    op.create_check_constraint(
        "ck_tasks_positive_actual",
        "tasks",
        "actual_hours IS NULL OR actual_hours > 0",
    )

    op.create_table(
        "skills",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("embedding", Vector(384), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("org_id", "id", name="uq_skills_org_id_id"),
        sa.UniqueConstraint("org_id", "name", name="uq_skills_org_name"),
    )
    op.create_index("ix_skills_org_id", "skills", ["org_id"])

    op.create_table(
        "user_skills",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proficiency", sa.Integer, nullable=False, server_default="3"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "org_id", "membership_id", "skill_id", name="uq_user_skills_pair"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "skill_id"],
            ["skills.org_id", "skills.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("proficiency BETWEEN 1 AND 5", name="ck_user_skills_prof"),
    )

    op.create_table(
        "task_skills",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "org_id", "task_id", "skill_id", name="uq_task_skills_pair"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "task_id"],
            ["tasks.org_id", "tasks.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "skill_id"],
            ["skills.org_id", "skills.id"],
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "availability",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("weekday", sa.Integer, nullable=False),
        sa.Column("hours_per_day", sa.Float, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "org_id", "membership_id", "weekday", name="uq_availability_day"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_availability_weekday"),
        sa.CheckConstraint(
            "hours_per_day >= 0 AND hours_per_day <= 24",
            name="ck_availability_hours",
        ),
    )

    op.create_table(
        "leaves",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("start_date", sa.Date, nullable=False),
        sa.Column("end_date", sa.Date, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="approved"),
        sa.Column("reason", sa.String(300), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("end_date >= start_date", name="ck_leaves_dates"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="ck_leaves_status"
        ),
    )
    op.create_index("ix_leaves_org_membership", "leaves", ["org_id", "membership_id"])

    op.create_table(
        "allocation_weights",
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("w_skill", sa.Float, nullable=False, server_default="0.4"),
        sa.Column("w_availability", sa.Float, nullable=False, server_default="0.3"),
        sa.Column("w_performance", sa.Float, nullable=False, server_default="0.2"),
        sa.Column("w_priority", sa.Float, nullable=False, server_default="0.1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("w_skill >= 0", name="ck_weights_skill_nonneg"),
        sa.CheckConstraint("w_availability >= 0", name="ck_weights_avail_nonneg"),
        sa.CheckConstraint("w_performance >= 0", name="ck_weights_perf_nonneg"),
        sa.CheckConstraint("w_priority >= 0", name="ck_weights_prio_nonneg"),
    )

    op.create_table(
        "recommendations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rank", sa.Integer, nullable=False),
        sa.Column("total_score", sa.Float, nullable=False),
        sa.Column(
            "breakdown",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("explanation", sa.Text, nullable=False),
        sa.Column(
            "warnings",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("org_id", "id", name="uq_recommendations_org_id_id"),
        sa.ForeignKeyConstraint(
            ["org_id", "task_id"],
            ["tasks.org_id", "tasks.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_recommendations_org_task", "recommendations", ["org_id", "task_id"]
    )

    op.create_table(
        "recommendation_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recommendation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "chosen_membership_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column(
            "decided_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("reason", sa.Text, nullable=False, server_default=""),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "org_id", "recommendation_id", name="uq_rec_decision_rec_id"
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "recommendation_id"],
            ["recommendations.org_id", "recommendations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "chosen_membership_id"],
            ["memberships.org_id", "memberships.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "decision IN ('accepted', 'overridden')", name="ck_rec_decision_type"
        ),
    )

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {table}
            USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            """
        )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON skills, user_skills, task_skills, availability, leaves, allocation_weights, recommendations, recommendation_decisions TO pm_runtime"
    )


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        op.drop_table(table)
    op.drop_constraint("ck_tasks_positive_actual", "tasks", type_="check")
    op.drop_column("tasks", "actual_hours")
