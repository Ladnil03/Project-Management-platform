"""Enable vector support on the dedicated application database."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    # pgvector can be provisioned independently and shared with other schemas.
    pass
