"""The guardian's weekly email: the choice and the last week (#378).

New table only (expand).

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-25 03:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "weekly_emails",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("wanted", sa.Boolean(), nullable=False),
        sa.Column("last_week", sa.Date(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_weekly_emails_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_weekly_emails_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_weekly_emails")),
        sa.UniqueConstraint("user_id", name=op.f("uq_weekly_emails_user_id")),
    )
    op.create_index(
        op.f("ix_weekly_emails_tenant_id"), "weekly_emails", ["tenant_id"], unique=False
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for statement in enable_rls("weekly_emails"):
        op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index(op.f("ix_weekly_emails_tenant_id"), table_name="weekly_emails")
    op.drop_table("weekly_emails")
