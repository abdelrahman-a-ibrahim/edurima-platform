"""Course videos and their transcoding state (#13).

A new table only (expand).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-24 04:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    now = sa.text("now()")
    op.create_table(
        "videos",
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(16), server_default="uploading", nullable=False),
        sa.Column("error", sa.String(40), nullable=True),
        # Source file and its upload in parts.
        sa.Column("source_key", sa.String(300), nullable=False),
        sa.Column("source_bytes", sa.BigInteger(), nullable=False),
        sa.Column("upload_id", sa.String(1024), nullable=True),
        # Which transcoder run owns the video.
        sa.Column("claim_id", sa.UUID(), nullable=True),
        sa.Column("claimed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        # The finished stream.
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("output_prefix", sa.String(300), nullable=True),
        sa.Column("renditions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("content_key", sa.LargeBinary(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "status IN ('uploading', 'uploaded', 'processing', 'ready', 'failed')",
            name=op.f("ck_videos_status"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_videos_tenant_id_tenants"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_videos")),
    )
    op.create_index(op.f("ix_videos_tenant_id"), "videos", ["tenant_id"])
    # The transcoder's search for work touches only unfinished videos.
    op.create_index(
        "ix_videos_work",
        "videos",
        ["status", "id"],
        postgresql_where=sa.text("status IN ('uploading', 'uploaded', 'processing')"),
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_table("videos")
