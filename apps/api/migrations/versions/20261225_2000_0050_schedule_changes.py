"""What students were told about each lecture's time (#423).

Expand only: two nullable columns on the lectures of a group.

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-25 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column(
        "cohort_sessions",
        sa.Column("announced_starts_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "cohort_sessions", sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True)
    )
    # Students of existing groups already know the current times.
    op.execute(
        "UPDATE cohort_sessions SET announced_starts_at = starts_at "
        "FROM cohorts WHERE cohorts.id = cohort_sessions.cohort_id "
        "AND cohorts.status <> 'draft' AND cohort_sessions.status <> 'cancelled'"
    )
    # The task that looks for changes runs every minute and finds few rows.
    op.create_index(
        "ix_cohort_sessions_changed_at",
        "cohort_sessions",
        ["changed_at"],
        postgresql_where=sa.text("changed_at IS NOT NULL"),
    )


def downgrade() -> None:
    """Undo this migration."""
    op.drop_index("ix_cohort_sessions_changed_at", table_name="cohort_sessions")
    op.drop_column("cohort_sessions", "changed_at")
    op.drop_column("cohort_sessions", "announced_starts_at")
