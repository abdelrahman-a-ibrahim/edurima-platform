"""Auth: Google account id on users (#82).

A new nullable column (expand); existing accounts are linked at their first
sign-in with Google.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-24 02:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("users", sa.Column("google_sub", sa.String(255), nullable=True))
    # One Google account is one Edurima account in each academy.
    op.create_unique_constraint(
        op.f("uq_users_tenant_id_google_sub"), "users", ["tenant_id", "google_sub"]
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_constraint(op.f("uq_users_tenant_id_google_sub"), "users", type_="unique")
    op.drop_column("users", "google_sub")
