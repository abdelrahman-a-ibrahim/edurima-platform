"""Certificates of completion (#425).

Expand only: a new table.

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-25 23:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        "certificates",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("course_id", sa.UUID(), nullable=True),
        sa.Column("cohort_id", sa.UUID(), nullable=True),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("student_name", sa.String(length=200), nullable=False),
        sa.Column("public_name", sa.String(length=200), nullable=False),
        sa.Column("course_title_en", sa.String(length=200), nullable=False),
        sa.Column("course_title_ar", sa.String(length=200), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_certificates_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_certificates_course_id_courses"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["cohort_id"],
            ["cohorts.id"],
            name=op.f("fk_certificates_cohort_id_cohorts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_certificates_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_certificates")),
        sa.UniqueConstraint("code", name=op.f("uq_certificates_code")),
    )
    for column in ("user_id", "course_id", "cohort_id", "tenant_id"):
        op.create_index(op.f(f"ix_certificates_{column}"), "certificates", [column])
    # At most one valid certificate per student for a group, and for a recorded course.
    op.create_index(
        "uq_certificates_group",
        "certificates",
        ["user_id", "cohort_id"],
        unique=True,
        postgresql_where=sa.text("withdrawn_at IS NULL AND cohort_id IS NOT NULL"),
    )
    op.create_index(
        "uq_certificates_course",
        "certificates",
        ["user_id", "course_id"],
        unique=True,
        postgresql_where=sa.text("withdrawn_at IS NULL AND cohort_id IS NULL"),
    )
    # Row-level security: a tenant only ever sees its own certificates.
    for statement in enable_rls("certificates"):
        op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table("certificates")
