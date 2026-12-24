"""The student an order is for, when a guardian pays (#374).

One nullable column (expand).

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-25 00:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("orders", sa.Column("student_id", sa.UUID(), nullable=True))
    op.create_index(op.f("ix_orders_student_id"), "orders", ["student_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_orders_student_id_users"),
        "orders",
        "users",
        ["student_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_constraint(op.f("fk_orders_student_id_users"), "orders", type_="foreignkey")
    op.drop_index(op.f("ix_orders_student_id"), table_name="orders")
    op.drop_column("orders", "student_id")
