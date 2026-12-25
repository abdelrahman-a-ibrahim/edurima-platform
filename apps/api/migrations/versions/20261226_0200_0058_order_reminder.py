"""One reminder before an unpaid order expires (#445).

Expand only: a new empty column. The old version of the API ignores it.

Revision ID: 0058
Revises: 0057
Create Date: 2026-12-26 02:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0058"
down_revision: str | None = "0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("orders", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Undo this migration."""
    op.drop_column("orders", "reminded_at")
