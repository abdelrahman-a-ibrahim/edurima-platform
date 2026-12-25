"""Organisations: places for teachers and managers in an agreement (#413).

A new column with a default (expand): agreements made before it get twenty.

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-25 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column(
        "agreements",
        sa.Column("staff_places", sa.Integer(), server_default=sa.text("20"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_agreements_staff_places_positive"), "agreements", "staff_places > 0"
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_constraint(op.f("ck_agreements_staff_places_positive"), "agreements", type_="check")
    op.drop_column("agreements", "staff_places")
