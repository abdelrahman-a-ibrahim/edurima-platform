"""Billing: payment proof (InstaPay screenshot) on orders (#152).

New nullable columns only (expand); existing orders have no proof.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-24 01:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    # Where the file is, the scan's verdict, and the exact version scanned.
    op.add_column("orders", sa.Column("proof_key", sa.String(300), nullable=True))
    op.add_column("orders", sa.Column("proof_status", sa.String(16), nullable=True))
    op.add_column("orders", sa.Column("proof_etag", sa.String(100), nullable=True))
    op.add_column(
        "orders", sa.Column("proof_uploaded_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        op.f("ck_orders_proof_status"),
        "orders",
        "proof_status IN ('scanning', 'clean', 'infected', 'invalid')",
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_constraint(op.f("ck_orders_proof_status"), "orders", type_="check")
    for column in ("proof_uploaded_at", "proof_etag", "proof_status", "proof_key"):
        op.drop_column("orders", column)
