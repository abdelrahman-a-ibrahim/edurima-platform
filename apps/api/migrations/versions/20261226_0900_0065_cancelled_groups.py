"""Why and when a group was cancelled (#465).

Expand only: two empty columns.

Revision ID: 0065
Revises: 0064
Create Date: 2026-12-26 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0065"
down_revision: str | None = "0064"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("cohorts", sa.Column("cancelled_at", sa.DateTime(timezone=True)))
    op.add_column("cohorts", sa.Column("cancel_reason", sa.Text()))


def downgrade() -> None:
    """Undo this migration."""
    op.drop_column("cohorts", "cancel_reason")
    op.drop_column("cohorts", "cancelled_at")
