"""Community: images of posts (#357).

New table only (expand).

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-24 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "community_images",
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("post_id", sa.UUID(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("alt", sa.String(length=200), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "status IN ('uploading', 'processing', 'ready', 'rejected')",
            name=op.f("ck_community_images_status"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_community_images_author_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_images_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_images_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_images")),
    )
    op.create_index(
        op.f("ix_community_images_author_id"), "community_images", ["author_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_images_post_id"), "community_images", ["post_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_images_tenant_id"), "community_images", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_community_images_unused",
        "community_images",
        ["updated_at"],
        unique=False,
        postgresql_where=sa.text("post_id IS NULL"),
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for statement in enable_rls("community_images"):
        op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_table("community_images")
