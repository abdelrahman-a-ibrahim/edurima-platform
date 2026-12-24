"""Capture attempts reported by the apps (#169).

A new table only (expand).

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-24 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        "capture_events",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("platform", sa.String(16), nullable=False),
        sa.Column("content_type", sa.String(16), nullable=False),
        sa.Column("content_id", sa.UUID(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('screenshot', 'recording')", name=op.f("ck_capture_events_kind")
        ),
        sa.CheckConstraint(
            "platform IN ('ios', 'android', 'windows', 'macos')",
            name=op.f("ck_capture_events_platform"),
        ),
        sa.CheckConstraint(
            "content_type IN ('lesson', 'lecture')", name=op.f("ck_capture_events_content_type")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_capture_events_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_capture_events_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_capture_events")),
    )
    op.create_index(op.f("ix_capture_events_tenant_id"), "capture_events", ["tenant_id"])
    op.create_index("ix_capture_events_user_id_id", "capture_events", ["user_id", "id"])
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for statement in enable_rls("capture_events"):
        op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_table("capture_events")
