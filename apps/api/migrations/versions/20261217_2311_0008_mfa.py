"""Auth: two-step sign-in data (#149).

Adds the recovery-code table, ``users.mfa_last_step`` (no TOTP code works
twice) and ``auth_refresh_tokens.mfa`` (the session passed the second
factor). Additive only: existing sessions get ``mfa = false``, so admins and
instructors log in again and set up an authenticator.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-17 23:11:47.063024
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    # One-time recovery codes, stored hashed.
    op.create_table(
        "auth_mfa_recovery_codes",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_auth_mfa_recovery_codes_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_mfa_recovery_codes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_mfa_recovery_codes")),
        sa.UniqueConstraint("code_hash", name=op.f("uq_auth_mfa_recovery_codes_code_hash")),
    )
    op.create_index(
        op.f("ix_auth_mfa_recovery_codes_tenant_id"),
        "auth_mfa_recovery_codes",
        ["tenant_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_auth_mfa_recovery_codes_user_id"),
        "auth_mfa_recovery_codes",
        ["user_id"],
        unique=False,
    )
    # Session and replay-protection columns.
    op.add_column(
        "auth_refresh_tokens",
        sa.Column("mfa", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("users", sa.Column("mfa_last_step", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    """Revert this migration."""
    # Reverse order of upgrade.
    op.drop_column("users", "mfa_last_step")
    op.drop_column("auth_refresh_tokens", "mfa")
    op.drop_index(op.f("ix_auth_mfa_recovery_codes_user_id"), table_name="auth_mfa_recovery_codes")
    op.drop_index(
        op.f("ix_auth_mfa_recovery_codes_tenant_id"), table_name="auth_mfa_recovery_codes"
    )
    op.drop_table("auth_mfa_recovery_codes")
