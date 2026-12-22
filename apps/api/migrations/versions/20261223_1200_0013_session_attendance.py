"""Cohorts: attendance of live lectures from Jitsi join/leave events (#176).

New table only (expand): one row per stay of a person in a lecture's room.
Nothing reads it until the Jitsi event webhook is configured.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-23 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    # One row per (lecture, person, join time); a stay ends when left_at is set.
    op.create_table(
        "session_attendance",
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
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
            "left_at IS NULL OR left_at >= joined_at",
            name=op.f("ck_session_attendance_left_after_join"),
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["cohort_sessions.id"],
            name=op.f("fk_session_attendance_session_id_cohort_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_session_attendance_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_session_attendance_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_attendance")),
        sa.UniqueConstraint(
            "session_id",
            "user_id",
            "joined_at",
            name=op.f("uq_session_attendance_session_id_user_id_joined_at"),
        ),
    )
    # Lookups by tenant and by person (data export and erasure).
    op.create_index(
        op.f("ix_session_attendance_tenant_id"), "session_attendance", ["tenant_id"], unique=False
    )
    op.create_index(
        op.f("ix_session_attendance_user_id"), "session_attendance", ["user_id"], unique=False
    )


def downgrade() -> None:
    """Revert this migration."""
    # Drop the indexes, then the table.
    op.drop_index(op.f("ix_session_attendance_user_id"), table_name="session_attendance")
    op.drop_index(op.f("ix_session_attendance_tenant_id"), table_name="session_attendance")
    op.drop_table("session_attendance")
