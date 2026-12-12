"""Baseline: empty schema; enables required PostgreSQL extensions.

Revision ID: 0001
Revises:
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Enable citext (case-insensitive emails, used from #72)."""
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")


def downgrade() -> None:
    """Drop the extension added by this migration."""
    op.execute("DROP EXTENSION IF EXISTS citext")
