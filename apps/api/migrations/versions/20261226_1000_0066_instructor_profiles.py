"""Public profiles of instructors (#466).

Expand only: a new table.

Revision ID: 0066
Revises: 0065
Create Date: 2026-12-26 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0066"
down_revision: str | None = "0065"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "instructor_profiles"
# The database refuses what the API should never send.
CHECKS = {
    "photo_status": "photo_status IN ('none', 'uploading', 'processing', 'ready', 'rejected')",
    "published": "(published IS NULL) = (published_at IS NULL)",
    "published_photo": "published IS NOT NULL OR published_photo_id IS NULL",
}


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        TABLE,
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("draft", postgresql.JSONB(), nullable=False),
        sa.Column("photo_id", sa.UUID()),
        sa.Column("photo_status", sa.String(12), nullable=False),
        sa.Column("waiting", sa.Boolean(), nullable=False),
        sa.Column("published", postgresql.JSONB()),
        sa.Column("published_photo_id", sa.UUID()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        *(
            sa.CheckConstraint(rule, name=op.f(f"ck_{TABLE}_{name}"))
            for name, rule in CHECKS.items()
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{TABLE}_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f(f"fk_{TABLE}_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        sa.UniqueConstraint("tenant_id", "user_id", name=op.f(f"uq_{TABLE}_tenant_id_user_id")),
        sa.UniqueConstraint("tenant_id", "slug", name=op.f(f"uq_{TABLE}_tenant_id_slug")),
    )
    for column in ("user_id", "tenant_id"):
        op.create_index(op.f(f"ix_{TABLE}_{column}"), TABLE, [column])
    # Row-level security: a tenant only ever sees its own rows.
    for statement in enable_rls(TABLE):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(TABLE)
