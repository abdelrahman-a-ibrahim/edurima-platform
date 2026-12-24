"""Attempts to record paid videos, as reported by our apps (#169)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

KINDS = ("screenshot", "recording")
PLATFORMS = ("ios", "android", "windows", "macos")
# What was on the screen: a recorded lesson, or a lecture (live or its recording).
CONTENT_TYPES = ("lesson", "lecture")


class CaptureEvent(IdMixin, TimestampMixin, TenantMixin, Base):
    """One attempt by one account."""

    __tablename__ = "capture_events"
    __table_args__ = (
        one_of("kind", KINDS, "kind"),
        one_of("platform", PLATFORMS, "platform"),
        one_of("content_type", CONTENT_TYPES, "content_type"),
        # One account's latest attempts (UUIDv7 ids are in time order).
        Index("ix_capture_events_user_id_id", "user_id", "id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(16))
    platform: Mapped[str] = mapped_column(String(16))
    content_type: Mapped[str] = mapped_column(String(16))
    # No foreign key: the note outlives a deleted lesson.
    content_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True))
    # When an admin looked at it. Reviewed attempts no longer count.
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
