"""Phase 3 GitHub App integration tables and RLS policies."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.create_table(
        "github_installations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organisations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("installation_id", sa.BigInteger, nullable=False, unique=True),
        sa.Column("account_login", sa.String(120), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column(
            "connected_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("disconnected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("org_id", "id", name="uq_gh_installations_org_id_id"),
        sa.CheckConstraint(
            "status IN ('active', 'disconnected')", name="ck_gh_inst_status"
        ),
    )
    op.create_index("ix_gh_installations_org_id", "github_installations", ["org_id"])

    op.create_table(
        "github_repositories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("installation_fk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("repo_id", sa.BigInteger, nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column(
            "is_selected", sa.Boolean, nullable=False, server_default=sa.text("true")
        ),
        sa.Column(
            "suggested_skills",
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
        sa.UniqueConstraint("org_id", "id", name="uq_gh_repos_org_id_id"),
        sa.UniqueConstraint("org_id", "repo_id", name="uq_gh_repos_org_repo"),
        sa.ForeignKeyConstraint(
            ["org_id", "installation_fk_id"],
            ["github_installations.org_id", "github_installations.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "project_id"],
            ["projects.org_id", "projects.id"],
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_gh_repos_org_project", "github_repositories", ["org_id", "project_id"]
    )

    op.create_table(
        "github_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("installation_fk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.String(120), nullable=False),
        sa.Column("event_type", sa.String(60), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("org_id", "delivery_id", name="uq_gh_events_org_delivery"),
        sa.ForeignKeyConstraint(
            ["org_id", "installation_fk_id"],
            ["github_installations.org_id", "github_installations.id"],
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_gh_events_org_processed", "github_events", ["org_id", "processed_at"]
    )

    op.create_table(
        "github_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("repository_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("item_type", sa.String(20), nullable=False),
        sa.Column("external_id", sa.BigInteger, nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cycle_time_hours", sa.Float, nullable=True),
        sa.Column("external_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "org_id",
            "repository_id",
            "item_type",
            "external_id",
            name="uq_gh_items_external",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "repository_id"],
            ["github_repositories.org_id", "github_repositories.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "item_type IN ('issue', 'pull_request')", name="ck_gh_items_type"
        ),
        sa.CheckConstraint(
            "state IN ('open', 'closed', 'merged')", name="ck_gh_items_state"
        ),
    )
    op.create_index("ix_gh_items_org_repo", "github_items", ["org_id", "repository_id"])

    op.execute("ALTER TABLE github_installations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE github_installations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY gh_installations_isolation ON github_installations
        USING (
            org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR installation_id = NULLIF(current_setting('app.github_installation_id', true), '')::bigint
        )
        WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )

    for table in ("github_repositories", "github_events", "github_items"):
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
        "GRANT SELECT, INSERT, UPDATE, DELETE ON github_installations, github_repositories, github_events, github_items TO pm_runtime"
    )


def downgrade() -> None:
    for table in (
        "github_items",
        "github_events",
        "github_repositories",
        "github_installations",
    ):
        op.drop_table(table)
