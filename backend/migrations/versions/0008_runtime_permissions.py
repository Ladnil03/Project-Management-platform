"""Narrow runtime privileges and separate membership discovery from writes."""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM pm_runtime")
    op.execute("GRANT SELECT ON alembic_version TO pm_runtime")
    op.execute("REVOKE UPDATE, DELETE ON audit_logs, activity_logs FROM pm_runtime")
    op.execute("DROP POLICY memberships_isolation ON memberships")
    op.execute("""
        CREATE POLICY memberships_isolation ON memberships
        USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    """)
    op.execute("""
        CREATE POLICY membership_discovery ON memberships FOR SELECT
        USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    """)


def downgrade() -> None:
    op.execute("DROP POLICY membership_discovery ON memberships")
    op.execute("DROP POLICY memberships_isolation ON memberships")
    op.execute("""
        CREATE POLICY memberships_isolation ON memberships
        USING (
            org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        )
        WITH CHECK (
            org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
            OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
        )
    """)
    op.execute("GRANT UPDATE, DELETE ON audit_logs, activity_logs TO pm_runtime")
