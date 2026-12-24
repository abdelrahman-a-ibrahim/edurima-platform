"""Community: reports, hidden content and suspensions (#358).

New tables and empty columns only (expand).

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-24 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "community_suspensions",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=False),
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
            name=op.f("fk_community_suspensions_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_community_suspensions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_suspensions")),
        sa.UniqueConstraint(
            "tenant_id", "user_id", name=op.f("uq_community_suspensions_tenant_id_user_id")
        ),
    )
    op.create_index(
        op.f("ix_community_suspensions_tenant_id"),
        "community_suspensions",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "community_reports",
        sa.Column("reporter_id", sa.UUID(), nullable=False),
        sa.Column("post_id", sa.UUID(), nullable=True),
        sa.Column("comment_id", sa.UUID(), nullable=True),
        sa.Column("reason", sa.String(length=16), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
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
            "reason IN ('spam', 'abuse', 'off_topic', 'other')",
            name=op.f("ck_community_reports_reason"),
        ),
        sa.CheckConstraint(
            "(post_id IS NULL) <> (comment_id IS NULL)",
            name=op.f("ck_community_reports_one_target"),
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"],
            ["community_comments.id"],
            name=op.f("fk_community_reports_comment_id_community_comments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["community_posts.id"],
            name=op.f("fk_community_reports_post_id_community_posts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["users.id"],
            name=op.f("fk_community_reports_reporter_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_community_reports_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_reports")),
        sa.UniqueConstraint(
            "reporter_id", "comment_id", name=op.f("uq_community_reports_reporter_id_comment_id")
        ),
        sa.UniqueConstraint(
            "reporter_id", "post_id", name=op.f("uq_community_reports_reporter_id_post_id")
        ),
    )
    op.create_index(
        op.f("ix_community_reports_comment_id"), "community_reports", ["comment_id"], unique=False
    )
    op.create_index(
        "ix_community_reports_open",
        "community_reports",
        ["id"],
        unique=False,
        postgresql_where=sa.text("decided_at IS NULL"),
    )
    op.create_index(
        op.f("ix_community_reports_post_id"), "community_reports", ["post_id"], unique=False
    )
    op.create_index(
        op.f("ix_community_reports_tenant_id"), "community_reports", ["tenant_id"], unique=False
    )
    op.add_column(
        "community_comments", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "community_posts", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True)
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("community_reports", "community_suspensions"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_column("community_posts", "hidden_at")
    op.drop_column("community_comments", "hidden_at")
    op.drop_table("community_reports")
    op.drop_table("community_suspensions")
