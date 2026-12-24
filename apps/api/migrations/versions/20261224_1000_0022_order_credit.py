"""What a student already paid for courses of a series, taken off its price (#327).

A new column with a default, and the amounts rule that includes it (expand).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-24 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_orders_amounts_consistent"


def upgrade() -> None:
    """Apply this migration."""
    op.add_column(
        "orders", sa.Column("credit_minor", sa.Integer(), server_default="0", nullable=False)
    )
    op.drop_constraint(op.f(NAME), "orders", type_="check")
    op.create_check_constraint(
        op.f(NAME),
        "orders",
        "subtotal_minor >= 0 AND credit_minor >= 0 AND discount_minor >= 0 "
        "AND amount_minor >= 0 "
        "AND amount_minor = subtotal_minor - credit_minor - discount_minor",
    )


def downgrade() -> None:
    """Revert this migration (refused while an order has a credit)."""
    op.drop_constraint(op.f(NAME), "orders", type_="check")
    op.create_check_constraint(
        op.f(NAME),
        "orders",
        "subtotal_minor >= 0 AND discount_minor >= 0 AND amount_minor >= 0 "
        "AND amount_minor = subtotal_minor - discount_minor",
    )
    op.drop_column("orders", "credit_minor")
