"""The public profile of an instructor (#466)."""

from datetime import datetime
from typing import Any, Literal, get_args
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

PhotoStatus = Literal["none", "uploading", "processing", "ready", "rejected"]


class InstructorProfile(IdMixin, TimestampMixin, TenantMixin, Base):
    """What an instructor wrote, and the copy of it that visitors see.

    Both texts have the shape of ``schemas.ProfileText``. Visitors only ever get
    ``published``, so a change shows once an admin has read it.
    """

    __tablename__ = "instructor_profiles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id"),
        UniqueConstraint("tenant_id", "slug"),
        one_of("photo_status", get_args(PhotoStatus), "photo_status"),
        CheckConstraint("(published IS NULL) = (published_at IS NULL)", name="published"),
        CheckConstraint(
            "published IS NOT NULL OR published_photo_id IS NULL", name="published_photo"
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # The page's address. Made from the name once and then kept, so links stay alive.
    slug: Mapped[str] = mapped_column(String(80))
    draft: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The newest photo. Its files are in the folder ``photos.folder`` names.
    photo_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    photo_status: Mapped[PhotoStatus] = mapped_column(String(12), default="none")
    # True until an admin has published or refused what is written now.
    waiting: Mapped[bool] = mapped_column(default=True)
    published: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    published_photo_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
