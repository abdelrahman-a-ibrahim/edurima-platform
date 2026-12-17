"""Cohorts: waitlist for full cohorts (#127).

One row per student queued for a seat; a partial unique index allows one
active (waiting or offered) entry per student and cohort.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17 15:33:15.420470
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    # The queue table.
    op.create_table(
        "cohort_waitlist",
        sa.Column("cohort_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("offered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("offer_expires_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('waiting', 'offered', 'claimed', 'left', 'expired')",
            name=op.f("ck_cohort_waitlist_status"),
        ),
        sa.ForeignKeyConstraint(
            ["cohort_id"],
            ["cohorts.id"],
            name=op.f("fk_cohort_waitlist_cohort_id_cohorts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_cohort_waitlist_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_cohort_waitlist_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cohort_waitlist")),
    )
    # Lookups: offers to expire, the queue order, a student's entries, one active entry each.
    op.create_index(
        "ix_cohort_waitlist_offer_expiry",
        "cohort_waitlist",
        ["offer_expires_at"],
        unique=False,
        postgresql_where=sa.text("status = 'offered'"),
    )
    op.create_index(
        "ix_cohort_waitlist_queue",
        "cohort_waitlist",
        ["cohort_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_cohort_waitlist_tenant_id"), "cohort_waitlist", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_cohort_waitlist_user_id"), "cohort_waitlist", ["user_id"], unique=False
    )
    op.create_index(
        "uq_cohort_waitlist_active_user",
        "cohort_waitlist",
        ["cohort_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('waiting', 'offered')"),
    )


def downgrade() -> None:
    """Revert this migration."""
    # Indexes first, then the table.
    op.drop_index(
        "uq_cohort_waitlist_active_user",
        table_name="cohort_waitlist",
        postgresql_where=sa.text("status IN ('waiting', 'offered')"),
    )
    op.drop_index(op.f("ix_cohort_waitlist_user_id"), table_name="cohort_waitlist")
    op.drop_index(op.f("ix_cohort_waitlist_tenant_id"), table_name="cohort_waitlist")
    op.drop_index("ix_cohort_waitlist_queue", table_name="cohort_waitlist")
    op.drop_index(
        "ix_cohort_waitlist_offer_expiry",
        table_name="cohort_waitlist",
        postgresql_where=sa.text("status = 'offered'"),
    )
    op.drop_table("cohort_waitlist")
