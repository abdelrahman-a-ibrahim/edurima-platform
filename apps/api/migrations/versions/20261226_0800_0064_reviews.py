"""What students say about a course (#458).

Expand only: a new table.

Revision ID: 0064
Revises: 0063
Create Date: 2026-12-26 08:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0064"
down_revision: str | None = "0063"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "reviews"
# Column, the table it points to, and what happens when that row goes.
LINKS = (
    ("course_id", "courses", "CASCADE"),
    ("user_id", "users", "CASCADE"),
    ("tenant_id", "tenants", "RESTRICT"),
)
# The database refuses what the API should never send.
CHECKS = {
    "status": "status IN ('waiting', 'published', 'hidden')",
    "shown_name": "shown_name IN ('full', 'first', 'none')",
    "rating": "rating BETWEEN 1 AND 5",
    "hidden_reason": "(status = 'hidden') = (hidden_reason IS NOT NULL)",
}


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        TABLE,
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("by_guardian", sa.Boolean(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("shown_name", sa.String(8), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("hidden_reason", sa.String(12)),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        *(
            sa.CheckConstraint(rule, name=op.f(f"ck_{TABLE}_{name}"))
            for name, rule in CHECKS.items()
        ),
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
        sa.UniqueConstraint("course_id", "user_id", name=op.f(f"uq_{TABLE}_course_id_user_id")),
    )
    # The unique constraint already finds the reviews of a course.
    for column in ("user_id", "tenant_id"):
        op.create_index(op.f(f"ix_{TABLE}_{column}"), TABLE, [column])
    op.create_index("ix_reviews_status_updated_at", TABLE, ["status", "updated_at"])
    # Row-level security: a tenant only ever sees its own rows.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
