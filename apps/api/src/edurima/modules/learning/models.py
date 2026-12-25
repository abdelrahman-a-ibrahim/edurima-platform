"""Enrollments (who may access what) and the lessons of recorded courses.

Access rights come only from an active enrollment. Enrollments are created by
the billing flow when an order is paid, or manually by an admin (audited).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

# moved: the student has a place in another group instead (#434).
ENROLLMENT_STATUSES = ("active", "cancelled", "refunded", "moved")
ENROLLMENT_SOURCES = ("paid", "manual", "free")


class Enrollment(IdMixin, TimestampMixin, TenantMixin, Base):
    """Grants a user access to exactly one cohort or one course."""

    __tablename__ = "enrollments"
    __table_args__ = (
        one_of("status", ENROLLMENT_STATUSES, "status"),
        one_of("source", ENROLLMENT_SOURCES, "source"),
        # Exactly one target: a cohort or a course, never both or neither.
        CheckConstraint("num_nonnulls(cohort_id, course_id) = 1", name="one_target"),
        # A user can hold at most one active enrollment per cohort / per course.
        Index(
            "uq_enrollments_active_cohort",
            "user_id",
            "cohort_id",
            unique=True,
            postgresql_where=text("status = 'active' AND cohort_id IS NOT NULL"),
        ),
        Index(
            "uq_enrollments_active_course",
            "user_id",
            "course_id",
            unique=True,
            postgresql_where=text("status = 'active' AND course_id IS NOT NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    cohort_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="RESTRICT"), index=True
    )
    course_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="active")
    source: Mapped[str] = mapped_column(String(16), default="paid")
    # The order that paid for this enrollment (None for manual or free).
    order_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="RESTRICT")
    )
    # The group the order names, when an admin moved the student to this one (#434).
    # A refund of that order closes this place.
    bought_cohort_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="RESTRICT"), index=True
    )


class Lesson(IdMixin, TimestampMixin, TenantMixin, Base):
    """One lesson of a recorded course (#14)."""

    __tablename__ = "lessons"
    __table_args__ = (
        # Checked at commit, so lessons can swap places in one transaction.
        UniqueConstraint("course_id", "position", deferrable=True, initially="DEFERRED"),
    )

    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT")
    )
    # 1, 2, 3 ... in the order students watch them.
    position: Mapped[int]
    title_en: Mapped[str] = mapped_column(String(200))
    title_ar: Mapped[str] = mapped_column(String(200))
    # RESTRICT: a video that a lesson uses can't be deleted.
    video_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("videos.id", ondelete="RESTRICT"), index=True
    )
    # Students can watch from this moment (weekly drip). Empty: at once.
    release_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Plays only in our apps, even when its course does not ask for that (#170).
    app_only: Mapped[bool] = mapped_column(default=False, server_default=text("false"))


class LessonAttachment(IdMixin, TimestampMixin, TenantMixin, Base):
    """A file students download with a lesson (#15)."""

    __tablename__ = "lesson_attachments"

    lesson_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    # Shown to students and used as the name of the download.
    name: Mapped[str] = mapped_column(String(200))
    key: Mapped[str] = mapped_column(String(300))
    bytes: Mapped[int] = mapped_column(BigInteger)


class LessonProgress(IdMixin, TimestampMixin, TenantMixin, Base):
    """How far one student got in one lesson (#15)."""

    __tablename__ = "lesson_progress"
    __table_args__ = (UniqueConstraint("user_id", "lesson_id"),)

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    lesson_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("lessons.id", ondelete="CASCADE"), index=True
    )
    # Where to continue, in seconds.
    position_seconds: Mapped[int] = mapped_column(default=0, server_default="0")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
