"""Points, nicknames and point values of students aged 9 to 17 (#377).

New tables only (expand).

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-25 02:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "point_settings",
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("lecture", sa.Integer(), nullable=False),
        sa.Column("lesson", sa.Integer(), nullable=False),
        sa.Column("exercise", sa.Integer(), nullable=False),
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
            "lecture BETWEEN 0 AND 100 AND lesson BETWEEN 0 AND 100 AND exercise BETWEEN 0 AND 100",
            name=op.f("ck_point_settings_range"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_point_settings_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_point_settings")),
        sa.UniqueConstraint("tenant_id", name=op.f("uq_point_settings_tenant_id")),
    )
    op.create_index(
        op.f("ix_point_settings_tenant_id"), "point_settings", ["tenant_id"], unique=False
    )
    op.create_table(
        "point_entries",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("source_id", sa.UUID(), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column(
            "earned_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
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
            "kind IN ('lecture', 'lesson', 'exercise')", name=op.f("ck_point_entries_kind")
        ),
        sa.CheckConstraint("points > 0", name=op.f("ck_point_entries_points_positive")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_point_entries_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_point_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_point_entries")),
        sa.UniqueConstraint(
            "user_id", "kind", "source_id", name=op.f("uq_point_entries_user_id_kind_source_id")
        ),
    )
    op.create_index(
        op.f("ix_point_entries_tenant_id"), "point_entries", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_point_entries_week", "point_entries", ["tenant_id", "earned_at"], unique=False
    )
    op.create_table(
        "point_profiles",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("nick_word", sa.String(length=20), nullable=False),
        sa.Column("nick_number", sa.Integer(), nullable=False),
        sa.Column("on_board", sa.Boolean(), nullable=False),
        sa.Column("guardian_allows", sa.Boolean(), nullable=False),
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
            name=op.f("fk_point_profiles_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_point_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_point_profiles")),
        sa.UniqueConstraint(
            "tenant_id",
            "nick_word",
            "nick_number",
            name=op.f("uq_point_profiles_tenant_id_nick_word_nick_number"),
        ),
        sa.UniqueConstraint("user_id", name=op.f("uq_point_profiles_user_id")),
    )
    op.create_index(
        op.f("ix_point_profiles_tenant_id"), "point_profiles", ["tenant_id"], unique=False
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("point_settings", "point_entries", "point_profiles"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index(op.f("ix_point_profiles_tenant_id"), table_name="point_profiles")
    op.drop_table("point_profiles")
    op.drop_index("ix_point_entries_week", table_name="point_entries")
    op.drop_index(op.f("ix_point_entries_tenant_id"), table_name="point_entries")
    op.drop_table("point_entries")
    op.drop_index(op.f("ix_point_settings_tenant_id"), table_name="point_settings")
    op.drop_table("point_settings")
