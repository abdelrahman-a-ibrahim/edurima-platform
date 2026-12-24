"""Classes, members and invitations of organisations (#382).

New tables and one new column with a default (expand). The check on users gets wider.

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-25 06:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "organisation_members",
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=8), nullable=False),
        sa.Column("consent_by", sa.UUID(), nullable=True),
        sa.Column("consent_version", sa.String(length=20), nullable=True),
        sa.Column("consent_locale", sa.String(length=2), nullable=True),
        sa.Column("consent_ip", sa.String(length=64), nullable=True),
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
            "role IN ('manager', 'teacher', 'student')", name=op.f("ck_organisation_members_role")
        ),
        sa.CheckConstraint(
            "(consent_version IS NULL) = (consent_by IS NULL)",
            name=op.f("ck_organisation_members_consent_complete"),
        ),
        sa.ForeignKeyConstraint(
            ["consent_by"],
            ["users.id"],
            name=op.f("fk_organisation_members_consent_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_organisation_members_organisation_id_organisations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisation_members_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_organisation_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation_members")),
        sa.UniqueConstraint(
            "organisation_id",
            "user_id",
            "role",
            name=op.f("uq_organisation_members_organisation_id_user_id_role"),
        ),
    )
    op.create_index(
        op.f("ix_organisation_members_tenant_id"),
        "organisation_members",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organisation_members_user_id"), "organisation_members", ["user_id"], unique=False
    )
    op.create_table(
        "organisation_classes",
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.Column("agreement_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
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
            name=op.f("fk_organisation_classes_agreement_id_agreements"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_organisation_classes_organisation_id_organisations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisation_classes_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation_classes")),
    )
    op.create_index(
        op.f("ix_organisation_classes_agreement_id"),
        "organisation_classes",
        ["agreement_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organisation_classes_organisation_id"),
        "organisation_classes",
        ["organisation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organisation_classes_tenant_id"),
        "organisation_classes",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "organisation_class_courses",
        sa.Column("class_id", sa.UUID(), nullable=False),
        sa.Column("agreement_course_id", sa.UUID(), nullable=False),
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
            ["agreement_course_id"],
            ["agreement_courses.id"],
            name=op.f("fk_organisation_class_courses_agreement_course_id_agreement_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["organisation_classes.id"],
            name=op.f("fk_organisation_class_courses_class_id_organisation_classes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisation_class_courses_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation_class_courses")),
        sa.UniqueConstraint(
            "class_id",
            "agreement_course_id",
            name=op.f("uq_organisation_class_courses_class_id_agreement_course_id"),
        ),
    )
    op.create_index(
        op.f("ix_organisation_class_courses_agreement_course_id"),
        "organisation_class_courses",
        ["agreement_course_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organisation_class_courses_tenant_id"),
        "organisation_class_courses",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "organisation_class_members",
        sa.Column("class_id", sa.UUID(), nullable=False),
        sa.Column("member_id", sa.UUID(), nullable=False),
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
            ["class_id"],
            ["organisation_classes.id"],
            name=op.f("fk_organisation_class_members_class_id_organisation_classes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["organisation_members.id"],
            name=op.f("fk_organisation_class_members_member_id_organisation_members"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisation_class_members_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation_class_members")),
        sa.UniqueConstraint(
            "class_id", "member_id", name=op.f("uq_organisation_class_members_class_id_member_id")
        ),
    )
    op.create_index(
        op.f("ix_organisation_class_members_member_id"),
        "organisation_class_members",
        ["member_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organisation_class_members_tenant_id"),
        "organisation_class_members",
        ["tenant_id"],
        unique=False,
    )
    op.create_table(
        "organisation_invitations",
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.Column("class_id", sa.UUID(), nullable=True),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("role", sa.String(length=8), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
            "role <> 'student' OR class_id IS NOT NULL",
            name=op.f("ck_organisation_invitations_student_has_class"),
        ),
        sa.CheckConstraint(
            "role IN ('manager', 'teacher', 'student')",
            name=op.f("ck_organisation_invitations_role"),
        ),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["organisation_classes.id"],
            name=op.f("fk_organisation_invitations_class_id_organisation_classes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_organisation_invitations_organisation_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisation_invitations_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation_invitations")),
        sa.UniqueConstraint(
            "organisation_id",
            "email",
            "role",
            "class_id",
            "full_name",
            name="uq_organisation_invitations_person",
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(
        op.f("ix_organisation_invitations_class_id"),
        "organisation_invitations",
        ["class_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organisation_invitations_email"),
        "organisation_invitations",
        ["email"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organisation_invitations_tenant_id"),
        "organisation_invitations",
        ["tenant_id"],
        unique=False,
    )
    op.add_column(
        "users",
        sa.Column("school_account", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    # Written by hand: a school's account has no email and no guardian. Every row that
    # was allowed stays allowed, so the check passes at once.
    op.drop_constraint(op.f("ck_users_reachable"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_reachable"),
        "users",
        "email IS NOT NULL OR "
        "(username IS NOT NULL AND (guardian_id IS NOT NULL OR school_account))",
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in (
        "organisation_members",
        "organisation_classes",
        "organisation_class_courses",
        "organisation_class_members",
        "organisation_invitations",
    ):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration (refused by PostgreSQL while schools' accounts exist)."""
    op.drop_constraint(op.f("ck_users_reachable"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_reachable"),
        "users",
        "email IS NOT NULL OR (username IS NOT NULL AND guardian_id IS NOT NULL)",
    )
    op.drop_column("users", "school_account")
    op.drop_index(
        op.f("ix_organisation_invitations_tenant_id"), table_name="organisation_invitations"
    )
    op.drop_index(op.f("ix_organisation_invitations_email"), table_name="organisation_invitations")
    op.drop_index(
        op.f("ix_organisation_invitations_class_id"), table_name="organisation_invitations"
    )
    op.drop_table("organisation_invitations")
    op.drop_index(
        op.f("ix_organisation_class_members_tenant_id"), table_name="organisation_class_members"
    )
    op.drop_index(
        op.f("ix_organisation_class_members_member_id"), table_name="organisation_class_members"
    )
    op.drop_table("organisation_class_members")
    op.drop_index(
        op.f("ix_organisation_class_courses_tenant_id"), table_name="organisation_class_courses"
    )
    op.drop_index(
        op.f("ix_organisation_class_courses_agreement_course_id"),
        table_name="organisation_class_courses",
    )
    op.drop_table("organisation_class_courses")
    op.drop_index(op.f("ix_organisation_classes_tenant_id"), table_name="organisation_classes")
    op.drop_index(
        op.f("ix_organisation_classes_organisation_id"), table_name="organisation_classes"
    )
    op.drop_index(op.f("ix_organisation_classes_agreement_id"), table_name="organisation_classes")
    op.drop_table("organisation_classes")
    op.drop_index(op.f("ix_organisation_members_user_id"), table_name="organisation_members")
    op.drop_index(op.f("ix_organisation_members_tenant_id"), table_name="organisation_members")
    op.drop_table("organisation_members")
