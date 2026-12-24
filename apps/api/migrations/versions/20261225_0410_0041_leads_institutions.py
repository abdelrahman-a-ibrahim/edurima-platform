"""Requests from schools and universities (#380).

Expand only: more kinds, and three optional columns.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-25 04:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "kind IN ('consultation', 'infra_review', 'team_training')"
NEW = (
    "kind IN ('consultation', 'infra_review', 'team_training', "
    "'platform_access', 'curriculum', 'teacher_training')"
)


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("leads", sa.Column("org_type", sa.String(length=12), nullable=True))
    op.add_column("leads", sa.Column("students", sa.Integer(), nullable=True))
    op.add_column("leads", sa.Column("grades", sa.String(length=120), nullable=True))
    op.create_check_constraint(
        op.f("ck_leads_org_type"), "leads", "org_type IN ('school', 'university', 'company')"
    )
    op.drop_constraint(op.f("ck_leads_kind"), "leads", type_="check")
    op.create_check_constraint(op.f("ck_leads_kind"), "leads", NEW)


def downgrade() -> None:
    """Revert this migration. Requests of the new kinds can't be kept in the old shape."""
    op.execute(
        "DELETE FROM leads WHERE kind IN ('platform_access', 'curriculum', 'teacher_training')"
    )
    op.drop_constraint(op.f("ck_leads_kind"), "leads", type_="check")
    op.create_check_constraint(op.f("ck_leads_kind"), "leads", OLD)
    op.drop_constraint(op.f("ck_leads_org_type"), "leads", type_="check")
    op.drop_column("leads", "grades")
    op.drop_column("leads", "students")
    op.drop_column("leads", "org_type")
