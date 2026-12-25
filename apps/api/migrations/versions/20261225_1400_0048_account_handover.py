"""An account becomes its student's own at 18 (#412).

Expand only: a purpose and an address for one-time links, and when a student's
18th birthday was handled.

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-25 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TOKENS = "auth_one_time_tokens"
PURPOSE = "ck_auth_one_time_tokens_purpose"


def upgrade() -> None:
    """Apply this migration."""
    op.add_column(TOKENS, sa.Column("email", postgresql.CITEXT(), nullable=True))
    op.drop_constraint(op.f(PURPOSE), TOKENS, type_="check")
    op.create_check_constraint(
        op.f(PURPOSE), TOKENS, "purpose IN ('verify_email', 'reset_password', 'own_email')"
    )
    op.add_column(
        "young_students", sa.Column("grown_up_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_column("young_students", "grown_up_at")
    op.execute("DELETE FROM auth_one_time_tokens WHERE purpose = 'own_email'")
    op.drop_constraint(op.f(PURPOSE), TOKENS, type_="check")
    op.create_check_constraint(
        op.f(PURPOSE), TOKENS, "purpose IN ('verify_email', 'reset_password')"
    )
    op.drop_column(TOKENS, "email")
