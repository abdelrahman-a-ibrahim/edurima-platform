"""Messages to the students of a group (#433).

Expand only: a new table.

Revision ID: 0053
Revises: 0052
Create Date: 2026-12-26 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Column, the table it points to, and what happens when that row goes.
LINKS = (
    ("cohort_id", "cohorts", "CASCADE"),
    ("author_id", "users", "SET NULL"),
    ("tenant_id", "tenants", "RESTRICT"),
)


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        "cohort_messages",
        sa.Column("cohort_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=True),
        sa.Column("author_name", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        *(
            sa.ForeignKeyConstraint(
                [column],
                [f"{table}.id"],
                name=op.f(f"fk_cohort_messages_{column}_{table}"),
                ondelete=rule,
            )
            for column, table, rule in LINKS
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cohort_messages")),
    )
    for column, _, _ in LINKS:
        op.create_index(op.f(f"ix_cohort_messages_{column}"), "cohort_messages", [column])
    # Row-level security: a tenant only ever sees its own messages.
    for statement in enable_rls("cohort_messages"):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table("cohort_messages")
