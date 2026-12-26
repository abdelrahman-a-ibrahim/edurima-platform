"""How students pay by InstaPay, set from the admin panel (#484).

Expand only: a new table.

Revision ID: 0071
Revises: 0070
Create Date: 2026-12-26 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0071"
down_revision: str | None = "0070"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "transfer_settings"


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        TABLE,
        sa.Column("address", sa.String(100), nullable=False),
        sa.Column("holder", sa.String(120), nullable=False),
        sa.Column("hold_hours", sa.Integer(), nullable=False),
        sa.Column("reminder_hours", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("hold_hours BETWEEN 2 AND 168", name=op.f(f"ck_{TABLE}_hold_hours")),
        # The reminder comes in the second half of the hold.
        sa.CheckConstraint(
            "reminder_hours BETWEEN 0 AND hold_hours / 2", name=op.f(f"ck_{TABLE}_reminder_hours")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f(f"fk_{TABLE}_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        # One row per academy.
        sa.UniqueConstraint("tenant_id", name=op.f(f"uq_{TABLE}_tenant_id")),
    )
    op.create_index(op.f(f"ix_{TABLE}_tenant_id"), TABLE, ["tenant_id"])
    # Row-level security: a tenant only ever sees its own row.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
