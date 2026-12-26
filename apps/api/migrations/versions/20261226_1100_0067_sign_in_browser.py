"""Which browser a sign-in came from (#468).

Expand only: one empty column. Older sign-ins keep it empty, so the next sign-in
of an account that existed before counts as a new browser once.

Revision ID: 0067
Revises: 0066
Create Date: 2026-12-26 11:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0067"
down_revision: str | None = "0066"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("auth_refresh_tokens", sa.Column("browser_hash", sa.String(length=64)))


def downgrade() -> None:
    """Undo this migration."""
    op.drop_column("auth_refresh_tokens", "browser_hash")
