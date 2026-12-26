"""Tell students once that a lecture has a recording (#455).

Expand only: a new empty column, so recordings that are already there send nothing.

Revision ID: 0061
Revises: 0060
Create Date: 2026-12-26 05:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0061"
down_revision: str | None = "0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column(
        "cohort_sessions",
        sa.Column("recording_news_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Undo this migration."""
    op.drop_column("cohort_sessions", "recording_news_at")
