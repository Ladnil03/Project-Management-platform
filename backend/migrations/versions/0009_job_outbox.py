"""Transactional delivery of tenant jobs."""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # This internal queue holds routing metadata only. Payloads stay behind job RLS.
    op.execute("""
        CREATE TABLE job_outbox (
            job_id uuid PRIMARY KEY, org_id uuid NOT NULL, job_type varchar(40) NOT NULL,
            available_at timestamptz NOT NULL DEFAULT now(),
            deliveries integer NOT NULL DEFAULT 0,
            FOREIGN KEY (org_id,job_id) REFERENCES background_jobs(org_id,id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_outbox_due ON job_outbox(available_at,job_id)")
    op.execute("ALTER TABLE job_outbox ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE job_outbox FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_outbox ON job_outbox
        USING (org_id=NULLIF(current_setting('app.current_org_id',true),'')::uuid)
    """)
    for action in ("SELECT", "UPDATE"):
        op.execute(f"""CREATE POLICY relay_{action.lower()} ON job_outbox FOR {action}
            USING (current_setting('app.job_relay',true)='on')""")
    op.execute(
        "GRANT SELECT, INSERT, DELETE, UPDATE(available_at,deliveries) ON job_outbox TO pm_runtime"
    )
    op.execute("""
        CREATE FUNCTION track_job_delivery() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.status='queued' THEN
                INSERT INTO public.job_outbox(job_id,org_id,job_type)
                VALUES(NEW.id,NEW.org_id,NEW.job_type) ON CONFLICT DO NOTHING;
            ELSIF NEW.status IN ('completed','failed','cancelled') THEN
                DELETE FROM public.job_outbox WHERE job_id=NEW.id AND org_id=NEW.org_id;
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""CREATE TRIGGER job_delivery AFTER INSERT OR UPDATE OF status ON background_jobs
        FOR EACH ROW EXECUTE FUNCTION track_job_delivery()""")
    # FORCE RLS applies to the migration owner too.
    op.execute("""DO $$ DECLARE tenant uuid;
        BEGIN
            FOR tenant IN SELECT id FROM organisations LOOP
                PERFORM set_config('app.current_org_id',tenant::text,true);
                INSERT INTO job_outbox(job_id,org_id,job_type)
                SELECT id,org_id,job_type FROM background_jobs WHERE org_id=tenant AND status='queued';
            END LOOP;
        END $$""")


def downgrade() -> None:
    op.execute("DROP TRIGGER job_delivery ON background_jobs")
    op.execute("DROP FUNCTION track_job_delivery()")
    op.execute("DROP TABLE job_outbox")
