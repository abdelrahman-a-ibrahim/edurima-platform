"""Orders of a full series, with what each one contains (#326).

A new table, and one more allowed value in ``orders.item_type`` (expand).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-24 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _item_types(allowed: str) -> None:
    """Replace the CHECK on ``orders.item_type``."""
    name = op.f("ck_orders_item_type")
    op.drop_constraint(name, "orders", type_="check")
    op.create_check_constraint(name, "orders", f"item_type IN ({allowed})")


def upgrade() -> None:
    """Apply this migration."""
    _item_types("'cohort', 'course', 'series'")
    now = sa.text("now()")
    op.create_table(
        "order_items",
        sa.Column("order_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("item_type", sa.String(16), nullable=False),
        sa.Column("item_id", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_order_items_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_items_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
        sa.UniqueConstraint("order_id", "item_id", name=op.f("uq_order_items_order_id_item_id")),
        sa.CheckConstraint(
            "item_type IN ('cohort', 'course')", name=op.f("ck_order_items_item_type")
        ),
    )
    op.create_index(op.f("ix_order_items_tenant_id"), "order_items", ["tenant_id"])
    op.create_index(op.f("ix_order_items_item_id"), "order_items", ["item_id"])


def downgrade() -> None:
    """Revert this migration (refused while orders of a series exist)."""
    op.drop_table("order_items")
    _item_types("'cohort', 'course'")
