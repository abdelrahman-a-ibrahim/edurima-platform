"""Courses for ages 9 to 17: profile and curriculum (#370).

New tables, and a column with a default (expand).

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-24 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "course_units",
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title_en", sa.String(length=160), nullable=False),
        sa.Column("title_ar", sa.String(length=160), nullable=False),
        sa.Column("body_en", sa.Text(), nullable=False),
        sa.Column("body_ar", sa.Text(), nullable=False),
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
        sa.CheckConstraint("position >= 1", name=op.f("ck_course_units_position_positive")),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_units_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_course_units_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_units")),
        sa.UniqueConstraint(
            "course_id", "position", name=op.f("uq_course_units_course_id_position")
        ),
    )
    op.create_index(op.f("ix_course_units_tenant_id"), "course_units", ["tenant_id"], unique=False)
    op.create_table(
        "course_young_profiles",
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("subject", sa.String(length=16), nullable=False),
        sa.Column("age_min", sa.Integer(), nullable=False),
        sa.Column("age_max", sa.Integer(), nullable=False),
        sa.Column("secondary", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("needs_en", sa.String(length=500), nullable=False),
        sa.Column("needs_ar", sa.String(length=500), nullable=False),
        sa.Column("project_en", sa.String(length=500), nullable=False),
        sa.Column("project_ar", sa.String(length=500), nullable=False),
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
            "subject IN ('programming', 'ai')", name=op.f("ck_course_young_profiles_subject")
        ),
        sa.CheckConstraint(
            "age_min >= 9 AND age_max <= 17 AND age_min <= age_max",
            name=op.f("ck_course_young_profiles_ages"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_young_profiles_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_course_young_profiles_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_young_profiles")),
        sa.UniqueConstraint("course_id", name=op.f("uq_course_young_profiles_course_id")),
    )
    op.create_index(
        op.f("ix_course_young_profiles_tenant_id"),
        "course_young_profiles",
        ["tenant_id"],
        unique=False,
    )
    op.add_column(
        "courses",
        sa.Column("audience", sa.String(length=8), server_default="adult", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_courses_audience"), "courses", "audience IN ('adult', 'young')"
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("course_units", "course_young_profiles"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_constraint(op.f("ck_courses_audience"), "courses", type_="check")
    op.drop_column("courses", "audience")
    op.drop_index(op.f("ix_course_young_profiles_tenant_id"), table_name="course_young_profiles")
    op.drop_table("course_young_profiles")
    op.drop_index(op.f("ix_course_units_tenant_id"), table_name="course_units")
    op.drop_table("course_units")
