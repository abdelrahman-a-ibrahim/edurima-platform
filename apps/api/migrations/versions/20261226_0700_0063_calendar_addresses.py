"""The private address a person's calendar reads (#457).

Expand only: a new table.

Revision ID: 0063
Revises: 0062
Create Date: 2026-12-26 07:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0063"
down_revision: str | None = "0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "calendar_addresses"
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
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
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
        sa.UniqueConstraint("user_id", name=op.f(f"uq_{TABLE}_user_id")),
        sa.UniqueConstraint("token_hash", name=op.f(f"uq_{TABLE}_token_hash")),
    )
    op.create_index(op.f(f"ix_{TABLE}_tenant_id"), TABLE, ["tenant_id"])
    # Row-level security: a tenant only ever sees its own rows.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
