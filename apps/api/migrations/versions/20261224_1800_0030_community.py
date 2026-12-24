"""Community: spaces, posts, comments and likes (#356).

New tables only (expand).

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-24 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "community_spaces",
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title_en", sa.String(length=80), nullable=False),
        sa.Column("title_ar", sa.String(length=80), nullable=False),
        sa.Column("description_en", sa.String(length=300), nullable=False),
        sa.Column("description_ar", sa.String(length=300), nullable=False),
        sa.Column("course_id", sa.UUID(), nullable=True),
        sa.Column("staff_posts_only", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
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
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_community_spaces_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_spaces_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_spaces")),
        sa.UniqueConstraint(
            "tenant_id", "course_id", name=op.f("uq_community_spaces_tenant_id_course_id")
        ),
        sa.UniqueConstraint("tenant_id", "slug", name=op.f("uq_community_spaces_tenant_id_slug")),
    )
    op.create_index(
        op.f("ix_community_spaces_tenant_id"), "community_spaces", ["tenant_id"], unique=False
    )
    op.create_table(
        "community_posts",
        sa.Column("space_id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("answer_id", sa.UUID(), nullable=True),
        sa.Column("pinned", sa.Boolean(), nullable=False),
        sa.Column("locked", sa.Boolean(), nullable=False),
        sa.Column("comment_count", sa.Integer(), nullable=False),
        sa.Column("like_count", sa.Integer(), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by", sa.String(length=16), nullable=True),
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
            "kind IN ('discussion', 'question')", name=op.f("ck_community_posts_kind")
        ),
        sa.CheckConstraint(
            "removed_by IN ('author', 'staff')", name=op.f("ck_community_posts_removed_by")
        ),
        sa.CheckConstraint(
            "comment_count >= 0 AND like_count >= 0",
            name=op.f("ck_community_posts_counts_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_community_posts_author_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["space_id"],
            ["community_spaces.id"],
            name=op.f("fk_community_posts_space_id_community_spaces"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_posts_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_posts")),
    )
    op.create_index(
        op.f("ix_community_posts_author_id"), "community_posts", ["author_id"], unique=False
    )
    op.create_index(
        "ix_community_posts_feed",
        "community_posts",
        ["space_id", "last_activity_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_community_posts_search",
        "community_posts",
        [sa.literal_column("to_tsvector('simple'::regconfig, (title::text || ' '::text) || body)")],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        op.f("ix_community_posts_tenant_id"), "community_posts", ["tenant_id"], unique=False
    )
    op.create_table(
        "community_comments",
        sa.Column("post_id", sa.UUID(), nullable=False),
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("like_count", sa.Integer(), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by", sa.String(length=16), nullable=True),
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
            "removed_by IN ('author', 'staff')", name=op.f("ck_community_comments_removed_by")
        ),
        sa.CheckConstraint(
            "like_count >= 0", name=op.f("ck_community_comments_likes_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_community_comments_author_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["community_comments.id"],
            name=op.f("fk_community_comments_parent_id_community_comments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_comments_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_comments_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_comments")),
    )
    op.create_index(
        op.f("ix_community_comments_author_id"), "community_comments", ["author_id"], unique=False
    )
    op.create_index(
        "ix_community_comments_post_id_id", "community_comments", ["post_id", "id"], unique=False
    )
    op.create_index(
        op.f("ix_community_comments_tenant_id"), "community_comments", ["tenant_id"], unique=False
    )
    op.create_table(
        "community_likes",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("post_id", sa.UUID(), nullable=True),
        sa.Column("comment_id", sa.UUID(), nullable=True),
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
            "(post_id IS NULL) <> (comment_id IS NULL)", name=op.f("ck_community_likes_one_target")
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"],
            ["community_comments.id"],
            name=op.f("fk_community_likes_comment_id_community_comments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_likes_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_likes_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_community_likes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_likes")),
        sa.UniqueConstraint(
            "user_id", "comment_id", name=op.f("uq_community_likes_user_id_comment_id")
        ),
        sa.UniqueConstraint("user_id", "post_id", name=op.f("uq_community_likes_user_id_post_id")),
    )
    op.create_index(
        op.f("ix_community_likes_comment_id"), "community_likes", ["comment_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_likes_post_id"), "community_likes", ["post_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_likes_tenant_id"), "community_likes", ["tenant_id"], unique=False
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("community_spaces", "community_posts", "community_comments", "community_likes"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    for table in ("community_likes", "community_comments", "community_posts", "community_spaces"):
        op.drop_table(table)
