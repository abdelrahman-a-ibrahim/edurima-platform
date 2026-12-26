"""Applying to teach needs no account, and invitations get a personal link (#482).

Applications from before get the name, address and language of their account.
Invitations from before have no link: an admin sends them again. This drops a
column, which is safe here: 0069 has never run outside a developer's machine.

Revision ID: 0070
Revises: 0069
Create Date: 2026-12-26 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0070"
down_revision: str | None = "0069"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPLICATIONS = "instructor_applications"
INVITATIONS = "instructor_invitations"


def upgrade() -> None:
    """Apply this migration."""
    # Who applied: from the account so far, from the form from now on.
    new = {"full_name": sa.String(120), "email": postgresql.CITEXT(), "locale": sa.String(2)}
    for name, kind in new.items():
        op.add_column(APPLICATIONS, sa.Column(name, kind, nullable=True))
    op.execute(
        f"UPDATE {APPLICATIONS} a SET full_name = u.full_name, email = u.email, "  # noqa: S608
        "locale = u.locale FROM users u WHERE u.id = a.user_id"
    )
    # An account without an address could not apply; nobody could answer it anyway.
    op.execute(f"DELETE FROM {APPLICATIONS} WHERE email IS NULL")  # noqa: S608
    for name in new:
        op.alter_column(APPLICATIONS, name, nullable=False)
    op.create_check_constraint(
        op.f(f"ck_{APPLICATIONS}_locale"), APPLICATIONS, "locale IN ('en', 'ar')"
    )
    op.create_index(op.f(f"ix_{APPLICATIONS}_email"), APPLICATIONS, ["email"])
    op.drop_column(APPLICATIONS, "user_id")

    op.add_column(INVITATIONS, sa.Column("full_name", sa.String(120), nullable=True))
    op.add_column(INVITATIONS, sa.Column("token_hash", sa.String(64), nullable=True))
    op.create_unique_constraint(op.f(f"uq_{INVITATIONS}_token_hash"), INVITATIONS, ["token_hash"])


def downgrade() -> None:
    """Undo this migration. Applications of people without an account are lost."""
    op.drop_constraint(op.f(f"uq_{INVITATIONS}_token_hash"), INVITATIONS, type_="unique")
    op.drop_column(INVITATIONS, "token_hash")
    op.drop_column(INVITATIONS, "full_name")

    op.add_column(APPLICATIONS, sa.Column("user_id", sa.UUID(), nullable=True))
    # The newest application of each account.
    op.execute(
        f"UPDATE {APPLICATIONS} a SET user_id = u.id FROM users u "  # noqa: S608
        "WHERE u.tenant_id = a.tenant_id AND u.email = a.email AND NOT EXISTS ("
        f"SELECT 1 FROM {APPLICATIONS} b WHERE b.tenant_id = a.tenant_id "
        "AND b.email = a.email AND b.id > a.id)"
    )
    op.execute(f"DELETE FROM {APPLICATIONS} WHERE user_id IS NULL")  # noqa: S608
    op.alter_column(APPLICATIONS, "user_id", nullable=False)
    op.create_foreign_key(
        op.f(f"fk_{APPLICATIONS}_user_id_users"),
        APPLICATIONS,
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f(f"ix_{APPLICATIONS}_user_id"), APPLICATIONS, ["user_id"])
    op.create_unique_constraint(
        op.f(f"uq_{APPLICATIONS}_tenant_id_user_id"), APPLICATIONS, ["tenant_id", "user_id"]
    )
    op.drop_index(op.f(f"ix_{APPLICATIONS}_email"), APPLICATIONS)
    op.drop_constraint(op.f(f"ck_{APPLICATIONS}_locale"), APPLICATIONS, type_="check")
    for name in ("locale", "email", "full_name"):
        op.drop_column(APPLICATIONS, name)
