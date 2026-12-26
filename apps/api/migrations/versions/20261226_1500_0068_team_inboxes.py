"""The team's own email address, set from the admin panel (#474).

Expand only: a new table.

Revision ID: 0068
Revises: 0067
Create Date: 2026-12-26 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0068"
down_revision: str | None = "0067"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "team_inboxes"


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        TABLE,
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("locale IN ('en', 'ar')", name=op.f(f"ck_{TABLE}_locale")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f(f"fk_{TABLE}_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        # One inbox per academy.
        sa.UniqueConstraint("tenant_id", name=op.f(f"uq_{TABLE}_tenant_id")),
    )
    op.create_index(op.f(f"ix_{TABLE}_tenant_id"), TABLE, ["tenant_id"])
    # Row-level security: a tenant only ever sees its own row.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
