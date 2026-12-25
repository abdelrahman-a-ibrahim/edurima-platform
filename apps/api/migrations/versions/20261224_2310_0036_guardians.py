"""Children's accounts owned by a guardian, birth dates and consent (#373).

New tables and columns, and users.email may be empty (expand).

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-24 23:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "guardian_consents",
        sa.Column("student_id", sa.UUID(), nullable=False),
        sa.Column("guardian_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=10), nullable=False),
        sa.Column("text_version", sa.String(length=20), nullable=False),
        sa.Column("locale", sa.String(length=2), nullable=False),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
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
            "action IN ('given', 'withdrawn')", name=op.f("ck_guardian_consents_action")
        ),
        sa.ForeignKeyConstraint(
            ["guardian_id"],
            ["users.id"],
            name=op.f("fk_guardian_consents_guardian_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["users.id"],
            name=op.f("fk_guardian_consents_student_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_guardian_consents_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guardian_consents")),
    )
    op.create_index(
        op.f("ix_guardian_consents_guardian_id"), "guardian_consents", ["guardian_id"], unique=False
    )
    op.create_index(
        "ix_guardian_consents_student_id", "guardian_consents", ["student_id", "id"], unique=False
    )
    op.create_index(
        op.f("ix_guardian_consents_tenant_id"), "guardian_consents", ["tenant_id"], unique=False
    )
    op.create_table(
        "young_students",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=False),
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
            name=op.f("fk_young_students_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_young_students_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_young_students")),
        sa.UniqueConstraint("user_id", name=op.f("uq_young_students_user_id")),
    )
    op.create_index(
        op.f("ix_young_students_tenant_id"), "young_students", ["tenant_id"], unique=False
    )
    op.add_column("users", sa.Column("username", postgresql.CITEXT(), nullable=True))
    op.add_column("users", sa.Column("guardian_id", sa.UUID(), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "awaiting_consent", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.alter_column("users", "email", existing_type=postgresql.CITEXT(), nullable=True)
    op.create_index(op.f("ix_users_guardian_id"), "users", ["guardian_id"], unique=False)
    op.create_unique_constraint(
        op.f("uq_users_tenant_id_username"), "users", ["tenant_id", "username"]
    )
    op.create_foreign_key(
        op.f("fk_users_guardian_id_users"),
        "users",
        "users",
        ["guardian_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    # Autogenerate doesn't see check constraints.
    op.create_check_constraint(
        op.f("ck_users_reachable"),
        "users",
        "email IS NOT NULL OR (username IS NOT NULL AND guardian_id IS NOT NULL)",
    )
    # Only the tenant's own rows, enforced by PostgreSQL (#37).
    for table in ("guardian_consents", "young_students"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Revert this migration (refused by PostgreSQL while children's accounts exist)."""
    op.drop_constraint(op.f("ck_users_reachable"), "users", type_="check")
    op.drop_constraint(op.f("fk_users_guardian_id_users"), "users", type_="foreignkey")
    op.drop_constraint(op.f("uq_users_tenant_id_username"), "users", type_="unique")
    op.drop_index(op.f("ix_users_guardian_id"), table_name="users")
    op.alter_column("users", "email", existing_type=postgresql.CITEXT(), nullable=False)
    op.drop_column("users", "awaiting_consent")
    op.drop_column("users", "guardian_id")
    op.drop_column("users", "username")
    op.drop_index(op.f("ix_young_students_tenant_id"), table_name="young_students")
    op.drop_table("young_students")
    op.drop_index(op.f("ix_guardian_consents_tenant_id"), table_name="guardian_consents")
    op.drop_index("ix_guardian_consents_student_id", table_name="guardian_consents")
    op.drop_index(op.f("ix_guardian_consents_guardian_id"), table_name="guardian_consents")
    op.drop_table("guardian_consents")
