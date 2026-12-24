"""The provider's id of the payment that paid an order (#102).

``orders.provider_payment_id`` tells a repeated webhook (same payment) from a
student who was charged twice (another payment), and is needed for refunds.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-24 12:00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Add the column; orders paid so far have no provider payment."""
    op.add_column("orders", sa.Column("provider_payment_id", sa.String(120), nullable=True))


def downgrade() -> None:
    """Remove the column."""
    op.drop_column("orders", "provider_payment_id")
