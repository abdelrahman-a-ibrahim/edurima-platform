"""Applications to teach, and invitations from admins (#476).

Expand only: two new tables.

Revision ID: 0069
Revises: 0068
Create Date: 2026-12-26 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from edurima.core.db.rls import enable_rls

revision: str = "0069"
down_revision: str | None = "0068"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPLICATIONS = "instructor_applications"
INVITATIONS = "instructor_invitations"


def _common(table: str) -> list[sa.schema.SchemaItem]:
    """The columns every table of a tenant has, and their keys."""
    now = sa.text("now()")
    return [
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f(f"fk_{table}_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        # Both rows go with the account.
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f(f"fk_{table}_user_id_users"),
            ondelete="CASCADE",
        ),
    ]


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        APPLICATIONS,
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("topic", sa.String(200), nullable=False),
        sa.Column("about", sa.String(2000), nullable=False),
        sa.Column("link", sa.String(300), nullable=True),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        *_common(APPLICATIONS),
        sa.CheckConstraint(
            "status IN ('waiting', 'approved', 'rejected')",
            name=op.f(f"ck_{APPLICATIONS}_status"),
        ),
        sa.CheckConstraint(
            "(status = 'waiting') = (decided_at IS NULL)", name=op.f(f"ck_{APPLICATIONS}_decided")
        ),
        # Nobody is refused without a word.
        sa.CheckConstraint(
            "(status = 'rejected') = (reason IS NOT NULL)", name=op.f(f"ck_{APPLICATIONS}_reason")
        ),
        # One application per account.
        sa.UniqueConstraint(
            "tenant_id", "user_id", name=op.f(f"uq_{APPLICATIONS}_tenant_id_user_id")
        ),
    )
    op.create_table(
        INVITATIONS,
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("locale", sa.String(2), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_id", sa.UUID(), nullable=True),
        *_common(INVITATIONS),
        sa.CheckConstraint("locale IN ('en', 'ar')", name=op.f(f"ck_{INVITATIONS}_locale")),
        sa.CheckConstraint(
            "user_id IS NULL OR accepted_at IS NOT NULL", name=op.f(f"ck_{INVITATIONS}_accepted")
        ),
        # One invitation per address; sending it again changes its date.
        sa.UniqueConstraint("tenant_id", "email", name=op.f(f"uq_{INVITATIONS}_tenant_id_email")),
    )
    for table in (APPLICATIONS, INVITATIONS):
        op.create_index(op.f(f"ix_{table}_tenant_id"), table, ["tenant_id"])
        op.create_index(op.f(f"ix_{table}_user_id"), table, ["user_id"])
        # Row-level security: a tenant only ever sees its own rows.
        for statement in enable_rls(table):
            op.execute(statement)


def downgrade() -> None:
    """Undo this migration."""
    op.drop_table(INVITATIONS)
    op.drop_table(APPLICATIONS)
