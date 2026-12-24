"""Leads: consulting and team-training requests (#32).

A new table only (expand).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-24 03:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        "leads",
        # What they want, and how far the team got.
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(16), server_default="new", nullable=False),
        # Who they are, as typed in the form.
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("company", sa.String(120), nullable=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("team_size", sa.Integer(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('consultation', 'infra_review', 'team_training')",
            name=op.f("ck_leads_kind"),
        ),
        sa.CheckConstraint(
            "status IN ('new', 'contacted', 'closed')", name=op.f("ck_leads_status")
        ),
        sa.CheckConstraint("locale IN ('en', 'ar')", name=op.f("ck_leads_locale")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_leads_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leads")),
    )
    op.create_index(op.f("ix_leads_tenant_id"), "leads", ["tenant_id"])
    op.create_index("ix_leads_tenant_id_status", "leads", ["tenant_id", "status", "id"])


def downgrade() -> None:
    """Revert this migration."""
    op.drop_table("leads")
