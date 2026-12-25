"""Course videos and how far each one got in the pipeline (#13)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, Index, LargeBinary, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

# uploading: the browser is sending parts. uploaded: waiting for the transcoder.
# processing: a transcoder holds it. ready: students can stream it.
STATUSES = ("uploading", "uploaded", "processing", "ready", "failed")


class Video(IdMixin, TimestampMixin, TenantMixin, Base):
    """One uploaded MP4 and the encrypted HLS stream made from it."""

    __tablename__ = "videos"
    __table_args__ = (
        one_of("status", STATUSES, "status"),
        # The transcoder looks for work in every tenant, oldest first.
        Index(
            "ix_videos_work",
            "status",
            "id",
            postgresql_where=text("status IN ('uploading', 'uploaded', 'processing')"),
        ),
    )

    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="uploading", server_default="uploading")
    # Why it failed: a short code the admin page translates.
    error: Mapped[str | None] = mapped_column(String(40))

    # --- Source file --------------------------------------------------------------
    source_key: Mapped[str] = mapped_column(String(300))
    # Announced when the upload starts, checked when it ends.
    source_bytes: Mapped[int] = mapped_column(BigInteger)
    # Set while parts are being uploaded.
    upload_id: Mapped[str | None] = mapped_column(String(1024))

    # --- Transcoder claim ----------------------------------------------------------
    # The run that owns the video. A run that lost its claim can't save anything.
    claim_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    claimed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")

    # --- Result ---------------------------------------------------------------------
    duration_seconds: Mapped[float | None]
    # Folder of the playlists, segments and poster of the run that finished.
    output_prefix: Mapped[str | None] = mapped_column(String(300))
    # [{"name": "720p", "width": 1280, "height": 720, "bandwidth": 2928000}, ...]
    renditions: Mapped[list[dict[str, object]] | None] = mapped_column(JSONB)
    # AES-128 key of the segments. The segments are in the bucket and the key is
    # here: a leak of only one of the two shows no video. Only the API hands it out.
    content_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Secret of the invisible watermark (#165). Set: every segment exists in two
    # versions, and each viewer gets their own mix.
    mark_key: Mapped[bytes | None] = mapped_column(LargeBinary)
