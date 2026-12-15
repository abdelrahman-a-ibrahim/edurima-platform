"""Live cohorts and their sessions.

A cohort is one run of a live course with a fixed seat limit (e.g. "Kubernetes,
24 January 2027 group"). Each cohort has scheduled live sessions. Seat accounting
uses ``seats_taken`` updated in the same transaction as the enrollment, with a
CHECK constraint so the database itself refuses overbooking.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

COHORT_STATUSES = ("draft", "open", "full", "running", "completed", "cancelled")
SESSION_STATUSES = ("scheduled", "live", "ended", "cancelled")


class Cohort(IdMixin, TimestampMixin, TenantMixin, Base):
    """One run of a live course with a seat limit and a schedule."""

    __tablename__ = "cohorts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        one_of("status", COHORT_STATUSES, "status"),
        # The database guarantees no overbooking, even under concurrent purchases.
        CheckConstraint(
            "seats_taken >= 0 AND seats_taken <= seat_limit", name="seats_within_limit"
        ),
        CheckConstraint(
            "(price_egp_minor IS NULL OR price_egp_minor >= 0) AND "
            "(price_usd_minor IS NULL OR price_usd_minor >= 0)",
            name="price_non_negative",
        ),
    )

    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), index=True
    )
    # URL identifier, e.g. "kubernetes-jan-2027".
    slug: Mapped[str] = mapped_column(String(80))
    name_en: Mapped[str] = mapped_column(String(160))
    name_ar: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16), default="draft")
    starts_on: Mapped[date] = mapped_column(Date)
    # IANA time zone the schedule is planned in; shown converted for each student.
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Cairo")
    seat_limit: Mapped[int] = mapped_column(Integer)
    seats_taken: Mapped[int] = mapped_column(Integer, default=0)
    # Optional price overrides; None means "use the course price".
    price_egp_minor: Mapped[int | None] = mapped_column(Integer)
    price_usd_minor: Mapped[int | None] = mapped_column(Integer)


class CohortSession(IdMixin, TimestampMixin, TenantMixin, Base):
    """A scheduled live session of a cohort (table ``cohort_sessions``)."""

    __tablename__ = "cohort_sessions"
    __table_args__ = (
        UniqueConstraint("cohort_id", "position"),
        UniqueConstraint("room_name"),
        one_of("status", SESSION_STATUSES, "status"),
        CheckConstraint("duration_minutes > 0", name="duration_positive"),
    )

    cohort_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="CASCADE"), index=True
    )
    # Order within the cohort: 1, 2, 3 ...
    position: Mapped[int] = mapped_column(Integer)
    title_en: Mapped[str] = mapped_column(String(160))
    title_ar: Mapped[str] = mapped_column(String(160))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # Planned length; joining stays open until the instructor ends the session.
    duration_minutes: Mapped[int] = mapped_column(Integer, default=120)
    status: Mapped[str] = mapped_column(String(16), default="scheduled")
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Unguessable Jitsi room name; entry still requires a personal JWT (#175).
    room_name: Mapped[str] = mapped_column(String(80))
    # Private object-storage key of the recording (never a public link).
    recording_key: Mapped[str | None] = mapped_column(String(300))
