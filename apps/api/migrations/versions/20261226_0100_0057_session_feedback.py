"""What students think of a lecture (#437).

Expand only: a new table.

Revision ID: 0057
Revises: 0056
Create Date: 2026-12-26 01:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0057"
down_revision: str | None = "0056"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "session_feedback"
# Column, the table it points to, and what happens when that row goes.
LINKS = (
    ("session_id", "cohort_sessions", "CASCADE"),
    ("user_id", "users", "CASCADE"),
    ("tenant_id", "tenants", "RESTRICT"),
)


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        TABLE,
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name=op.f(f"ck_{TABLE}_rating")),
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
        sa.UniqueConstraint("session_id", "user_id", name=op.f(f"uq_{TABLE}_session_id_user_id")),
    )
    # The unique constraint already finds the answers of a lecture.
    for column in ("user_id", "tenant_id"):
        op.create_index(op.f(f"ix_{TABLE}_{column}"), TABLE, [column])
    # Row-level security: a tenant only ever sees its own answers.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
