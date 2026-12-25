"""Projects with organisations (#385): stage, dates, notes and files.

New tables only (expand).

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-25 08:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from edurima.core.db.rls import enable_rls

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _common() -> tuple[sa.Column[object], ...]:
    """The columns that every table has."""
    now = sa.text("now()")
    return (
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
    )


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "organisation_projects",
        sa.Column("organisation_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("stage", sa.String(length=12), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        *_common(),
        sa.CheckConstraint(
            "stage IN ('planning', 'work', 'review', 'delivered', 'stopped')",
            name=op.f("ck_organisation_projects_stage"),
        ),
        sa.CheckConstraint(
            "due_on >= starts_on", name=op.f("ck_organisation_projects_dates_in_order")
        ),
        sa.ForeignKeyConstraint(
            ["organisation_id"],
            ["organisations.id"],
            name=op.f("fk_organisation_projects_organisation_id_organisations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisation_projects_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation_projects")),
    )
    op.create_table(
        "organisation_project_files",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("key", sa.String(length=300), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False),
        *_common(),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["organisation_projects.id"],
            name=op.f("fk_organisation_project_files_project_id_organisation_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_organisation_project_files_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisation_project_files")),
    )
    for table, column in (
        ("organisation_projects", "organisation_id"),
        ("organisation_projects", "tenant_id"),
        ("organisation_project_files", "project_id"),
        ("organisation_project_files", "tenant_id"),
    ):
        op.create_index(op.f(f"ix_{table}_{column}"), table, [column])
    for table in ("organisation_projects", "organisation_project_files"):
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Undo this migration. The files stay in storage."""
    op.drop_table("organisation_project_files")
    op.drop_table("organisation_projects")
