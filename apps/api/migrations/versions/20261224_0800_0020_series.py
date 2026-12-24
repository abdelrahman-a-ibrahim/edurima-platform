"""Series of courses (#323).

New tables only (expand).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-24 08:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _common(table: str) -> list[sa.schema.SchemaItem]:
    """Id, timestamps and tenant, as on every table."""
    now = sa.text("now()")
    return [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f(f"fk_{table}_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    ]


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "series",
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("title_en", sa.String(160), nullable=False),
        sa.Column("title_ar", sa.String(160), nullable=False),
        sa.Column("summary_en", sa.String(300), nullable=False),
        sa.Column("summary_ar", sa.String(300), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=False),
        sa.Column("description_ar", sa.Text(), nullable=False),
        sa.Column("price_egp_minor", sa.Integer(), nullable=False),
        sa.Column("price_usd_minor", sa.Integer(), nullable=False),
        *_common("series"),
        sa.UniqueConstraint("tenant_id", "slug", name=op.f("uq_series_tenant_id_slug")),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'archived')", name=op.f("ck_series_status")
        ),
        sa.CheckConstraint(
            "price_egp_minor >= 0 AND price_usd_minor >= 0",
            name=op.f("ck_series_price_non_negative"),
        ),
    )
    op.create_table(
        "series_courses",
        sa.Column("series_id", sa.UUID(), nullable=False),
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("level_en", sa.String(80), nullable=False),
        sa.Column("level_ar", sa.String(80), nullable=False),
        *_common("series_courses"),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["series.id"],
            name=op.f("fk_series_courses_series_id_series"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_series_courses_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("course_id", name=op.f("uq_series_courses_course_id")),
        sa.UniqueConstraint(
            "series_id",
            "position",
            name=op.f("uq_series_courses_series_id_position"),
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.CheckConstraint("position >= 1", name=op.f("ck_series_courses_position_positive")),
    )
    for table in ("series", "series_courses"):
        op.create_index(op.f(f"ix_{table}_tenant_id"), table, ["tenant_id"])


def downgrade() -> None:
    """Revert this migration."""
    op.drop_table("series_courses")
    op.drop_table("series")
