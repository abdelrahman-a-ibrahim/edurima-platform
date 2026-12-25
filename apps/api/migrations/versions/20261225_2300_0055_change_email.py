"""Changing the email of an account (#435).

Expand only: one more purpose for one-time links.

Revision ID: 0055
Revises: 0054
Create Date: 2026-12-25 23:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TOKENS = "auth_one_time_tokens"
PURPOSE = "ck_auth_one_time_tokens_purpose"


def upgrade() -> None:
    """Apply this migration."""
    op.drop_constraint(op.f(PURPOSE), TOKENS, type_="check")
    op.create_check_constraint(
        op.f(PURPOSE),
        TOKENS,
        "purpose IN ('verify_email', 'reset_password', 'own_email', 'new_email')",
    )


def downgrade() -> None:
    """Revert this migration."""
    op.execute("DELETE FROM auth_one_time_tokens WHERE purpose = 'new_email'")
    op.drop_constraint(op.f(PURPOSE), TOKENS, type_="check")
    op.create_check_constraint(
        op.f(PURPOSE), TOKENS, "purpose IN ('verify_email', 'reset_password', 'own_email')"
    )
