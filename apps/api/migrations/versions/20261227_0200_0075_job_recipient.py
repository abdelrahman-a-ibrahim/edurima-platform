"""Remember who an email went to after its content is dropped (#488).

Expand only: a new column and its index. The column goes with the job, after
``RETENTION_QUEUE_DAYS`` or when the account is deleted.

Revision ID: 0075
Revises: 0074
Create Date: 2026-12-27 02:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0075"
down_revision: str | None = "0074"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("jobs", sa.Column("recipient", sa.String(254), nullable=True))
    # Emails that still wait or failed hold their address; the sent ones dropped it.
    op.execute(
        "UPDATE jobs SET recipient = lower(payload->>'email') "
        "WHERE kind LIKE 'notifications.%' AND length(payload->>'email') BETWEEN 1 AND 254"
    )
    op.create_index(
        "ix_jobs_recipient",
        "jobs",
        ["tenant_id", "recipient", "id"],
        postgresql_where=sa.text("recipient IS NOT NULL"),
    )


def downgrade() -> None:
    """Undo this migration."""
    op.drop_index("ix_jobs_recipient", table_name="jobs")
    op.drop_column("jobs", "recipient")
