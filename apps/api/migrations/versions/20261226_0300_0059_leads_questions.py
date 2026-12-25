"""Questions from the help page (#446).

Expand only: one more kind of request.

Revision ID: 0059
Revises: 0058
Create Date: 2026-12-26 03:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = (
    "kind IN ('consultation', 'infra_review', 'team_training', "
    "'platform_access', 'curriculum', 'teacher_training')"
)
NEW = OLD.removesuffix(")") + ", 'question')"


def upgrade() -> None:
    """Apply this migration."""
    op.drop_constraint(op.f("ck_leads_kind"), "leads", type_="check")
    op.create_check_constraint(op.f("ck_leads_kind"), "leads", NEW)


def downgrade() -> None:
    """Undo this migration. Questions can't be kept in the old shape."""
    op.execute("DELETE FROM leads WHERE kind = 'question'")
    op.drop_constraint(op.f("ck_leads_kind"), "leads", type_="check")
    op.create_check_constraint(op.f("ck_leads_kind"), "leads", OLD)
