"""Community: notices and their email setting (#359).

New tables only (expand).

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-24 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "community_preferences",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("email_notices", sa.Boolean(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_preferences_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_community_preferences_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_preferences")),
        sa.UniqueConstraint(
            "tenant_id", "user_id", name=op.f("uq_community_preferences_tenant_id_user_id")
        ),
    )
    op.create_index(
        op.f("ix_community_preferences_tenant_id"),
        "community_preferences",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "community_notices",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("post_id", sa.UUID(), nullable=False),
        sa.Column("comment_id", sa.UUID(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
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
            "kind IN ('comment', 'reply', 'answer')", name=op.f("ck_community_notices_kind")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_community_notices_actor_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"],
            ["community_comments.id"],
            name=op.f("fk_community_notices_comment_id_community_comments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_notices_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_notices_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_community_notices_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_notices")),
        sa.UniqueConstraint(
            "user_id",
            "comment_id",
            "kind",
            name=op.f("uq_community_notices_user_id_comment_id_kind"),
        ),
    )
    op.create_index(
        op.f("ix_community_notices_actor_id"), "community_notices", ["actor_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_notices_comment_id"), "community_notices", ["comment_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_notices_post_id"), "community_notices", ["post_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_notices_tenant_id"), "community_notices", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_community_notices_user_id_id", "community_notices", ["user_id", "id"], unique=False
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("community_notices", "community_preferences"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_table("community_notices")
    op.drop_table("community_preferences")
