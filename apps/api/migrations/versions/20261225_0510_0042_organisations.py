"""Organisations and their agreements (#381).

New tables only (expand).

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-25 05:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "organisations",
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("org_type", sa.String(length=12), nullable=False),
        sa.Column("contact_name", sa.String(length=120), nullable=False),
        sa.Column("contact_email", postgresql.CITEXT(), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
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
        sa.CheckConstraint(
            "org_type IN ('school', 'university', 'company')",
            name=op.f("ck_organisations_org_type"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisations_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisations")),
    )
    op.create_index(
        op.f("ix_organisations_tenant_id"), "organisations", ["tenant_id"], unique=False
    )
    op.create_table(
        "agreements",
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("seats", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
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
            "status IN ('draft', 'active', 'ended')", name=op.f("ck_agreements_status")
        ),
        sa.CheckConstraint("ends_on >= starts_on", name=op.f("ck_agreements_dates_in_order")),
        sa.CheckConstraint("seats > 0", name=op.f("ck_agreements_seats_positive")),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_agreements_organisation_id_organisations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_agreements_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agreements")),
    )
    op.create_index(
        op.f("ix_agreements_organisation_id"), "agreements", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_agreements_tenant_id"), "agreements", ["tenant_id"], unique=False)
    op.create_table(
        "agreement_courses",
        sa.Column("agreement_id", sa.UUID(), nullable=False),
        sa.Column("course_id", sa.UUID(), nullable=False),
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
            ["agreement_id"],
            ["agreements.id"],
            name=op.f("fk_agreement_courses_agreement_id_agreements"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_agreement_courses_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_agreement_courses_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agreement_courses")),
        sa.UniqueConstraint(
            "agreement_id", "course_id", name=op.f("uq_agreement_courses_agreement_id_course_id")
        ),
    )
    op.create_index(
        op.f("ix_agreement_courses_course_id"), "agreement_courses", ["course_id"], unique=False
    )
    op.create_index(
        op.f("ix_agreement_courses_tenant_id"), "agreement_courses", ["tenant_id"], unique=False
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("organisations", "agreements", "agreement_courses"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index(op.f("ix_agreement_courses_tenant_id"), table_name="agreement_courses")
    op.drop_index(op.f("ix_agreement_courses_course_id"), table_name="agreement_courses")
    op.drop_table("agreement_courses")
    op.drop_index(op.f("ix_agreements_tenant_id"), table_name="agreements")
    op.drop_index(op.f("ix_agreements_organisation_id"), table_name="agreements")
    op.drop_table("agreements")
    op.drop_index(op.f("ix_organisations_tenant_id"), table_name="organisations")
    op.drop_table("organisations")
