"""Courses and lessons that play only in the apps (#170).

New columns with a default only (expand).

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-24 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("courses", "lessons")


def upgrade() -> None:
    """Apply this migration."""
    for table in TABLES:
        op.add_column(
            table, sa.Column("app_only", sa.Boolean(), server_default=sa.false(), nullable=False)
        )


def downgrade() -> None:
    """Revert this migration."""
    for table in TABLES:
        op.drop_column(table, "app_only")
