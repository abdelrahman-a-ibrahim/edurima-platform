"""Catalog: add the "workshop" course kind (#194).

Widens the ``ck_courses_kind`` CHECK constraint. Old code never writes
"workshop", so this is backward-compatible (expand only).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-18 00:10:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Allow live, recorded and workshop courses."""
    # Postgres can't alter a CHECK in place: drop it and add the wider one.
    op.drop_constraint(op.f("ck_courses_kind"), "courses", type_="check")
    op.create_check_constraint(
        op.f("ck_courses_kind"), "courses", "kind IN ('live', 'recorded', 'workshop')"
    )


def downgrade() -> None:
    """Go back to live and recorded only (fails while workshop courses exist)."""
    op.drop_constraint(op.f("ck_courses_kind"), "courses", type_="check")
    op.create_check_constraint(op.f("ck_courses_kind"), "courses", "kind IN ('live', 'recorded')")
