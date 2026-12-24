"""The secret of a video's invisible watermark (#165).

A new nullable column only (expand).

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-24 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("videos", sa.Column("mark_key", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    """Revert this migration."""
    op.drop_column("videos", "mark_key")
