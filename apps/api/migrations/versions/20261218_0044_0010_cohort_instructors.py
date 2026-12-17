"""Cohorts: instructors assigned to cohorts (#255).

New table only (expand): instructors reach just the cohorts they are assigned
to. Until rows exist, instructors reach no cohort; admins reach all.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-18 00:44:04.847318
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    # One row per (cohort, instructor); unique so an instructor is assigned once.
    op.create_table(
        "cohort_instructors",
        sa.Column("cohort_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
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
            ["cohort_id"],
            ["cohorts.id"],
            name=op.f("fk_cohort_instructors_cohort_id_cohorts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_cohort_instructors_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_cohort_instructors_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cohort_instructors")),
        sa.UniqueConstraint(
            "cohort_id", "user_id", name=op.f("uq_cohort_instructors_cohort_id_user_id")
        ),
    )
    # Lookups by tenant and by instructor ("my cohorts", access checks).
    op.create_index(
        op.f("ix_cohort_instructors_tenant_id"), "cohort_instructors", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_cohort_instructors_user_id"), "cohort_instructors", ["user_id"], unique=False
    )


def downgrade() -> None:
    """Revert this migration."""
    # Drop the indexes, then the table.
    op.drop_index(op.f("ix_cohort_instructors_user_id"), table_name="cohort_instructors")
    op.drop_index(op.f("ix_cohort_instructors_tenant_id"), table_name="cohort_instructors")
    op.drop_table("cohort_instructors")
