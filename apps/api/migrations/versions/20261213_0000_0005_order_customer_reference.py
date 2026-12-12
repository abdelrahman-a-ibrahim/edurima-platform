"""Orders: customer payment reference.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12 23:00:06.105041
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("orders", sa.Column("customer_reference", sa.String(length=120), nullable=True))


def downgrade() -> None:
    """Revert this migration."""
    op.drop_column("orders", "customer_reference")
