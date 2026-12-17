"""Auth: record the client country on refresh tokens (#168).

Nullable column only (expand): existing rows stay valid. Feeds the
account-sharing alert, which counts distinct countries per student.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-18 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    # Two-letter ISO country from Cloudflare; null when unknown.
    op.add_column("auth_refresh_tokens", sa.Column("country", sa.String(length=2), nullable=True))


def downgrade() -> None:
    """Revert this migration."""
    # Dropping loses only alert history, never session state.
    op.drop_column("auth_refresh_tokens", "country")
