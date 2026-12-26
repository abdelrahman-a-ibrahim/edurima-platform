"""Who wants to hear when a product opens (#454).

Expand only: a new table.

Revision ID: 0060
Revises: 0059
Create Date: 2026-12-26 04:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "launch_alerts"
# Column, the table it points to, and what happens when that row goes.
LINKS = (
    ("user_id", "users", "CASCADE"),
    ("tenant_id", "tenants", "RESTRICT"),
)


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        TABLE,
        sa.Column("product", sa.String(16), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "product IN ('live', 'workshop', 'recorded', 'labs')",
            name=op.f(f"ck_{TABLE}_product"),
        ),
        *(
            sa.ForeignKeyConstraint(
                [column],
                [f"{table}.id"],
                name=op.f(f"fk_{TABLE}_{column}_{table}"),
                ondelete=rule,
            )
            for column, table, rule in LINKS
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        sa.UniqueConstraint("product", "user_id", name=op.f(f"uq_{TABLE}_product_user_id")),
    )
    # The unique constraint already finds the people of a product.
    for column in ("user_id", "tenant_id"):
        op.create_index(op.f(f"ix_{TABLE}_{column}"), TABLE, [column])
    # Row-level security: a tenant only ever sees its own requests.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
