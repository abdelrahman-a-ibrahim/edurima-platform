"""A lower price for a group until a moment (#485).

Expand only: three new columns, empty for every group.

Revision ID: 0072
Revises: 0071
Create Date: 2026-12-26 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0072"
down_revision: str | None = "0071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EGP, USD, UNTIL = "early_price_egp_minor", "early_price_usd_minor", "early_until"
CHECKS = {
    # An early price always has an end, and dollars never come alone.
    "early_price_complete": f"({UNTIL} IS NULL) = ({EGP} IS NULL) AND "
    f"({USD} IS NULL OR {UNTIL} IS NOT NULL)",
    "early_price_positive": f"({EGP} IS NULL OR {EGP} > 0) AND ({USD} IS NULL OR {USD} > 0)",
}


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("cohorts", sa.Column(EGP, sa.Integer(), nullable=True))
    op.add_column("cohorts", sa.Column(USD, sa.Integer(), nullable=True))
    op.add_column("cohorts", sa.Column(UNTIL, sa.DateTime(timezone=True), nullable=True))
    for name, rule in CHECKS.items():
        op.create_check_constraint(op.f(f"ck_cohorts_{name}"), "cohorts", rule)


def downgrade() -> None:
    """Undo this migration. Groups go back to their normal price."""
    for name in CHECKS:
        op.drop_constraint(op.f(f"ck_cohorts_{name}"), "cohorts", type_="check")
    for column in (UNTIL, USD, EGP):
        op.drop_column("cohorts", column)
