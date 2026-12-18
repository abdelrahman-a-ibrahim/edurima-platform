"""Auth: mark accounts deleted by their owner (#159).

Nullable column only (expand): a deleted account stays as an anonymised row,
because purchase records the law makes us keep still point to it.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-18 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    # When the owner deleted the account; null for live accounts.
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Revert this migration."""
    # The anonymised rows stay anonymised; only the marker goes.
    op.drop_column("users", "deleted_at")
