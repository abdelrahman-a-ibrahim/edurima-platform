"""Files of live lectures (#424).

Expand only: a new table.

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-25 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        "session_files",
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("key", sa.String(length=300), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["cohort_sessions.id"],
            name=op.f("fk_session_files_session_id_cohort_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_session_files_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_files")),
    )
    op.create_index(op.f("ix_session_files_session_id"), "session_files", ["session_id"])
    op.create_index(op.f("ix_session_files_tenant_id"), "session_files", ["tenant_id"])
    # Row-level security: a tenant only ever sees its own files.
    for statement in enable_rls("session_files"):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table("session_files")
