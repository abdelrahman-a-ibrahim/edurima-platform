"""One review of one course by one student (#458)."""

from datetime import datetime
from typing import Literal, get_args
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

ReviewStatus = Literal["waiting", "published", "hidden"]
# The name visitors see.
ShownName = Literal["full", "first", "none"]
# Why an admin may hide one. "It is a bad review" is not a reason.
HiddenReason = Literal["abuse", "private", "off_topic", "fake"]


class Review(IdMixin, TimestampMixin, TenantMixin, Base):
    """A review. Taking it back deletes the row; changing it makes it wait again."""

    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("course_id", "user_id"),
        one_of("status", get_args(ReviewStatus), "status"),
        one_of("shown_name", get_args(ShownName), "shown_name"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        # Nothing is hidden without a reason.
        CheckConstraint("(status = 'hidden') = (hidden_reason IS NOT NULL)", name="hidden_reason"),
        # The admin's list, the oldest first.
        Index("ix_reviews_status_updated_at", "status", "updated_at"),
    )

    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE")
    )
    # Who took the course. A guardian writes for a child (``by_guardian``).
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    by_guardian: Mapped[bool] = mapped_column(default=False)
    rating: Mapped[int] = mapped_column(SmallInteger)
    # Plain text, exactly as written: admins publish or hide, they never edit.
    text: Mapped[str] = mapped_column(Text)
    shown_name: Mapped[ShownName] = mapped_column(String(8))
    # When they agreed that it is shown to everybody.
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[ReviewStatus] = mapped_column(String(12), default="waiting")
    hidden_reason: Mapped[HiddenReason | None] = mapped_column(String(12))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
