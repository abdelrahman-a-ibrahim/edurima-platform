"""Refunds of orders (#421).

Expand only: a new table, and the total given back on each order.

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-25 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.add_column(
        "orders", sa.Column("refunded_minor", sa.Integer(), server_default="0", nullable=False)
    )
    # NOT VALID, then VALIDATE: checking the old rows doesn't block checkouts.
    op.execute(
        "ALTER TABLE orders ADD CONSTRAINT ck_orders_refunded_within_amount "
        "CHECK (refunded_minor BETWEEN 0 AND amount_minor) NOT VALID"
    )
    op.execute("ALTER TABLE orders VALIDATE CONSTRAINT ck_orders_refunded_within_amount")
    op.create_table(
        "order_refunds",
        sa.Column("order_id", sa.UUID(), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=16), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("item_ids", postgresql.ARRAY(sa.UUID()), nullable=False),
        sa.Column("idempotency_key", sa.String(length=80), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "reason IN ('window', 'not_delivered', 'goodwill', 'other')",
            name=op.f("ck_order_refunds_reason"),
        ),
        sa.CheckConstraint("amount_minor >= 0", name=op.f("ck_order_refunds_amount_non_negative")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_refunds_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_order_refunds_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_refunds")),
        sa.UniqueConstraint(
            "order_id", "idempotency_key", name=op.f("uq_order_refunds_order_id_idempotency_key")
        ),
    )
    op.create_index(op.f("ix_order_refunds_tenant_id"), "order_refunds", ["tenant_id"])
    for statement in enable_rls("order_refunds"):
        op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_table("order_refunds")
    op.drop_constraint(op.f("ck_orders_refunded_within_amount"), "orders", type_="check")
    op.drop_column("orders", "refunded_minor")
