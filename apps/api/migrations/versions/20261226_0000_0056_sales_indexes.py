"""Indexes for the sales report (#436): payments and refunds by day.

Revision ID: 0056
Revises: 0055
Create Date: 2026-12-26 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_index(
        "ix_orders_paid_at",
        "orders",
        ["tenant_id", "paid_at"],
        postgresql_where=sa.text("paid_at IS NOT NULL"),
    )
    op.create_index("ix_order_refunds_created_at", "order_refunds", ["tenant_id", "created_at"])


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index("ix_order_refunds_created_at", table_name="order_refunds")
    op.drop_index("ix_orders_paid_at", table_name="orders")
