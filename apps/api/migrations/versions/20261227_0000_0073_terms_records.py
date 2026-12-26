"""Who agreed to which legal texts, and when (#486).

Expand only: a new table.

Revision ID: 0073
Revises: 0072
Create Date: 2026-12-27 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0073"
down_revision: str | None = "0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "terms_records"


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        TABLE,
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("place", sa.String(12), nullable=False),
        sa.Column("documents", postgresql.ARRAY(sa.String(20)), nullable=False),
        sa.Column("text_version", sa.String(20), nullable=False),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("order_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "place IN ('signup', 'google', 'instructor', 'checkout')",
            name=op.f(f"ck_{TABLE}_place"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{TABLE}_user_id_users"), ondelete="CASCADE"
        ),
        # An order is never deleted; if one ever is, the agreement itself stays.
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f(f"fk_{TABLE}_order_id_orders"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f(f"fk_{TABLE}_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        # A repeated checkout request finds its order again: one record per order.
        sa.UniqueConstraint("tenant_id", "order_id", name=op.f(f"uq_{TABLE}_tenant_id_order_id")),
    )
    op.create_index(op.f(f"ix_{TABLE}_tenant_id"), TABLE, ["tenant_id"])
    op.create_index(f"ix_{TABLE}_user_id", TABLE, ["user_id", "id"])
    # Row-level security: a tenant only ever sees its own rows.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
