"""Places given and moved by an admin (#434).

Expand only: a nullable column, and one more allowed status.

Revision ID: 0054
Revises: 0053
Create Date: 2026-12-26 01:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0054"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = ("active", "cancelled", "refunded")
AFTER = (*BEFORE, "moved")


def _allow(statuses: tuple[str, ...]) -> None:
    """Replace the list of statuses the database accepts."""
    op.drop_constraint(op.f("ck_enrollments_status"), "enrollments", type_="check")
    listed = ", ".join(f"'{status}'" for status in statuses)
    op.create_check_constraint(
        op.f("ck_enrollments_status"), "enrollments", f"status IN ({listed})"
    )


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("enrollments", sa.Column("bought_cohort_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_enrollments_bought_cohort_id_cohorts"),
        "enrollments",
        "cohorts",
        ["bought_cohort_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(op.f("ix_enrollments_bought_cohort_id"), "enrollments", ["bought_cohort_id"])
    _allow(AFTER)


def downgrade() -> None:
    """Undo this migration."""
    # The older version knows no moved places; for it they are places that ended.
    op.execute("UPDATE enrollments SET status = 'cancelled' WHERE status = 'moved'")
    _allow(BEFORE)
    op.drop_column("enrollments", "bought_cohort_id")
