"""When the provider was last asked about an order (#103).

``orders.provider_checked_at`` spaces out the questions the reconciliation job
asks about orders that are still unpaid.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-24 13:00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Add the column; empty means never asked."""
    op.add_column(
        "orders", sa.Column("provider_checked_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Remove the column."""
    op.drop_column("orders", "provider_checked_at")
