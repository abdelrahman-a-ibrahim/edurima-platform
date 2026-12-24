"""Tell me when a group opens: who asked, per course (#371).

New table only (expand).

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-24 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "course_alerts",
        sa.Column("course_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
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
            name=op.f("fk_course_alerts_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_course_alerts_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_course_alerts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_alerts")),
    )
    op.create_index(
        op.f("ix_course_alerts_tenant_id"), "course_alerts", ["tenant_id"], unique=False
    )
    op.create_index(op.f("ix_course_alerts_user_id"), "course_alerts", ["user_id"], unique=False)
    op.create_index("uq_course_alerts_user", "course_alerts", ["course_id", "user_id"], unique=True)
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for statement in enable_rls("course_alerts"):
        op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index("uq_course_alerts_user", table_name="course_alerts")
    op.drop_index(op.f("ix_course_alerts_user_id"), table_name="course_alerts")
    op.drop_index(op.f("ix_course_alerts_tenant_id"), table_name="course_alerts")
    op.drop_table("course_alerts")
