"""Programming and AI games in Edurima NextGen (#406).

New table only (expand).

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-25 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        "games",
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("subject", sa.String(length=16), nullable=False),
        sa.Column("age_min", sa.Integer(), nullable=False),
        sa.Column("age_max", sa.Integer(), nullable=False),
        sa.Column("secondary", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title_en", sa.String(length=160), nullable=False),
        sa.Column("title_ar", sa.String(length=160), nullable=False),
        sa.Column("summary_en", sa.String(length=300), nullable=False),
        sa.Column("summary_ar", sa.String(length=300), nullable=False),
        sa.Column("how_en", sa.Text(), nullable=False),
        sa.Column("how_ar", sa.Text(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("file_key", sa.String(length=300), nullable=True),
        sa.Column("file_name", sa.String(length=200), nullable=False),
        sa.Column("file_bytes", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("subject IN ('programming', 'ai')", name=op.f("ck_games_subject")),
        sa.CheckConstraint(
            "age_min >= 9 AND age_max <= 17 AND age_min <= age_max", name=op.f("ck_games_ages")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_games_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_games")),
        sa.UniqueConstraint("tenant_id", "slug", name=op.f("uq_games_tenant_id_slug")),
    )
    op.create_index(op.f("ix_games_tenant_id"), "games", ["tenant_id"])
    for statement in enable_rls("games"):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration. The files stay in storage."""
    op.drop_table("games")
