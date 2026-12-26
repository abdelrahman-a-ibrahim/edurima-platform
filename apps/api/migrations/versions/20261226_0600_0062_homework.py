"""Homework of a group, what students hand in, and its files (#456).

Expand only: three new tables.

Revision ID: 0062
Revises: 0061
Create Date: 2026-12-26 06:00:00
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0062"
down_revision: str | None = "0061"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("homework", "homework_works", "homework_files")


def _common(table: str) -> list[Any]:
    """Columns and constraints every table has."""
    now = sa.text("now()")
    return [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        _link(table, "tenant_id", "tenants", "RESTRICT"),
    ]


def _link(table: str, column: str, target: str, rule: str) -> sa.ForeignKeyConstraint:
    """A foreign key and what happens when the row it points to goes."""
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=name, ondelete=rule)


def upgrade() -> None:
    """Apply this migration."""
    # What the instructor asks for.
    op.create_table(
        "homework",
        sa.Column("cohort_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("last_day", sa.Date(), nullable=False),
        _link("homework", "cohort_id", "cohorts", "CASCADE"),
        *_common("homework"),
    )
    # One row per student and homework.
    op.create_table(
        "homework_works",
        sa.Column("homework_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("links", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("handed_in_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True)),
        sa.Column("answered_by", sa.UUID()),
        sa.CheckConstraint(
            "status IN ('handed_in', 'accepted', 'again')", name=op.f("ck_homework_works_status")
        ),
        _link("homework_works", "homework_id", "homework", "CASCADE"),
        _link("homework_works", "user_id", "users", "CASCADE"),
        _link("homework_works", "answered_by", "users", "SET NULL"),
        sa.UniqueConstraint(
            "homework_id", "user_id", name=op.f("uq_homework_works_homework_id_user_id")
        ),
        *_common("homework_works"),
    )
    op.create_table(
        "homework_files",
        sa.Column("homework_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("key", sa.String(300), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("etag", sa.String(200), nullable=False),
        sa.CheckConstraint(
            "status IN ('scanning', 'clean', 'refused')", name=op.f("ck_homework_files_status")
        ),
        _link("homework_files", "homework_id", "homework", "CASCADE"),
        _link("homework_files", "user_id", "users", "CASCADE"),
        sa.UniqueConstraint("key", name=op.f("uq_homework_files_key")),
        *_common("homework_files"),
    )
    # The unique constraint of homework_works already finds the work of a homework.
    for table, columns in (
        ("homework", ("cohort_id", "tenant_id")),
        ("homework_works", ("user_id", "status", "answered_by", "tenant_id")),
        ("homework_files", ("homework_id", "user_id", "tenant_id")),
    ):
        for column in columns:
            op.create_index(op.f(f"ix_{table}_{column}"), table, [column])
    # Row-level security: a tenant only ever sees its own rows.
    for table in TABLES:
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    for table in reversed(TABLES):
        op.drop_table(table)
