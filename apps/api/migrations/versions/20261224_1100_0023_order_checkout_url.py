"""Hosted payment page of an order (#101).

``orders.checkout_url`` is where the student pays (Paymob). It is kept so that
coming back to the order opens the same payment, not a second one.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-24 11:00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Add the column; existing orders have no hosted page."""
    op.add_column("orders", sa.Column("checkout_url", sa.Text(), nullable=True))


def downgrade() -> None:
    """Remove the column."""
    op.drop_column("orders", "checkout_url")
