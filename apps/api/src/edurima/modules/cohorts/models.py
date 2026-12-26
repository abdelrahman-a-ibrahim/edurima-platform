"""Live cohorts and their sessions.

A cohort is one run of a live course with a fixed seat limit (e.g. "Kubernetes,
24 January 2027 group"). Each cohort has scheduled live sessions. Seat accounting
uses ``seats_taken`` updated in the same transaction as the enrollment, with a
CHECK constraint so the database itself refuses overbooking.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

# private: for the classes of an organisation (#383). Never listed and never sold.
COHORT_STATUSES = ("draft", "open", "full", "running", "private", "completed", "cancelled")
SESSION_STATUSES = ("scheduled", "live", "ended", "cancelled")
# waiting: in the queue; offered: a freed seat is held for them until offer_expires_at;
# claimed: they started checkout with the held seat; left / expired: no longer queued.
WAITLIST_STATUSES = ("waiting", "offered", "claimed", "left", "expired")
# Statuses that still count as "on the waitlist" (at most one per student and cohort).
ACTIVE_WAITLIST_STATUSES = ("waiting", "offered")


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
        # An early price always has an end, and dollars never come alone.
        CheckConstraint(
            "(early_until IS NULL) = (early_price_egp_minor IS NULL) AND "
            "(early_price_usd_minor IS NULL OR early_until IS NOT NULL)",
            name="early_price_complete",
        ),
        CheckConstraint(
            "(early_price_egp_minor IS NULL OR early_price_egp_minor > 0) AND "
            "(early_price_usd_minor IS NULL OR early_price_usd_minor > 0)",
            name="early_price_positive",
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
    # A lower price until a moment (#485); all empty: none. See ``pricing.price_now``.
    early_price_egp_minor: Mapped[int | None] = mapped_column(Integer)
    early_price_usd_minor: Mapped[int | None] = mapped_column(Integer)
    early_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the group was called off, and what its students were told (#465).
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)


class CohortSession(IdMixin, TimestampMixin, TenantMixin, Base):
    """A scheduled live session of a cohort (table ``cohort_sessions``)."""

    __tablename__ = "cohort_sessions"
    __table_args__ = (
        UniqueConstraint("cohort_id", "position"),
        UniqueConstraint("room_name"),
        one_of("status", SESSION_STATUSES, "status"),
        CheckConstraint("duration_minutes > 0", name="duration_positive"),
        # Few lectures have a change to announce (#423).
        Index(
            "ix_cohort_sessions_changed_at",
            "changed_at",
            postgresql_where=text("changed_at IS NOT NULL"),
        ),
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
    # Set while the lecture has a first recording its students weren't told about (#455).
    recording_news_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The start time people were told; empty for a lecture nobody heard of yet (#423).
    announced_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set while the lecture has a change nobody was emailed about.
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessionFile(IdMixin, TimestampMixin, TenantMixin, Base):
    """A file students of the group download with a lecture (#424)."""

    __tablename__ = "session_files"

    session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohort_sessions.id", ondelete="CASCADE"), index=True
    )
    # Shown to students and used as the name of the download.
    name: Mapped[str] = mapped_column(String(200))
    key: Mapped[str] = mapped_column(String(300))
    bytes: Mapped[int] = mapped_column(BigInteger)


class CohortMessage(IdMixin, TimestampMixin, TenantMixin, Base):
    """What an admin or instructor wrote to the students of a group (#433).

    The id is chosen by the sender's browser, so sending twice is one message.
    """

    __tablename__ = "cohort_messages"

    cohort_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="CASCADE"), index=True
    )
    # Empty when the author's account is gone; the name stays.
    author_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    author_name: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(120))
    # Plain text; readers never see it as HTML.
    body: Mapped[str] = mapped_column(Text)
    # Taken off the page: the text is emptied, the row still counts for the day.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CalendarAddress(IdMixin, TimestampMixin, TenantMixin, Base):
    """The private address a person's calendar reads their lectures from (#457).

    Only the hash is stored: the address is shown once, when it is made.
    """

    __tablename__ = "calendar_addresses"

    # One each: a new address replaces the old one.
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)


class CourseAlert(IdMixin, TimestampMixin, TenantMixin, Base):
    """Someone who wants one email when a course has a group to book (#371).

    The row is deleted once the email is on its way.
    """

    __tablename__ = "course_alerts"
    __table_args__ = (Index("uq_course_alerts_user", "course_id", "user_id", unique=True),)

    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class LaunchAlert(IdMixin, TimestampMixin, TenantMixin, Base):
    """Someone who wants one email when a product opens (#454).

    The row is deleted once the email is on its way.
    """

    __tablename__ = "launch_alerts"
    __table_args__ = (
        UniqueConstraint("product", "user_id"),
        CheckConstraint("product IN ('live', 'workshop', 'recorded', 'labs')", name="product"),
    )

    product: Mapped[str] = mapped_column(String(16))
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Set when the product opened: the email goes out in one of the next rounds.
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WaitlistEntry(IdMixin, TimestampMixin, TenantMixin, Base):
    """A student queued for a seat in a full cohort (table ``cohort_waitlist``).

    The queue order is ``created_at`` then ``id``. When a seat frees up it stays
    taken in ``cohorts.seats_taken`` and is held for the first waiting student
    (status "offered") until the offer expires, so nobody else can grab it.
    """

    __tablename__ = "cohort_waitlist"
    __table_args__ = (
        one_of("status", WAITLIST_STATUSES, "status"),
        # One active entry per student and cohort (rejoining after leaving is allowed).
        Index(
            "uq_cohort_waitlist_active_user",
            "cohort_id",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('waiting', 'offered')"),
        ),
        # Finding "who is next" and a student's position.
        Index("ix_cohort_waitlist_queue", "cohort_id", "status", "created_at"),
        # The periodic sweep looks for offers past their deadline.
        Index(
            "ix_cohort_waitlist_offer_expiry",
            "offer_expires_at",
            postgresql_where=text("status = 'offered'"),
        ),
    )

    cohort_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="waiting")
    # Set when a held seat is offered; the student must start checkout before it expires.
    offered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offer_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CohortInstructor(IdMixin, TimestampMixin, TenantMixin, Base):
    """An instructor assigned to teach one cohort (#255).

    Instructors reach only their own cohorts: they can see the schedule, join as
    moderator and start or end lectures there, and nowhere else. Admins assign
    and remove them from the cohort's admin page (audited); admins themselves
    reach every cohort without a row here.
    """

    __tablename__ = "cohort_instructors"
    __table_args__ = (UniqueConstraint("cohort_id", "user_id"),)

    cohort_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="CASCADE")
    )
    # Index: "which cohorts does this instructor teach" (dashboard, access checks).
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class SessionAttendance(IdMixin, TimestampMixin, TenantMixin, Base):
    """One stay of one person in a live lecture's Jitsi room (#176).

    Built from the Jitsi server's join and leave events. A student who drops
    and reconnects has several rows; the admin report merges them. The person
    is the user id from the signed join ticket (never a typed name), so a row
    always points at a real account.
    """

    __tablename__ = "session_attendance"
    __table_args__ = (
        # One row per stay: Jitsi resends an event on errors, and a leave event
        # repeats the join time, so (session, user, joined_at) identifies it.
        UniqueConstraint("session_id", "user_id", "joined_at"),
        CheckConstraint("left_at IS NULL OR left_at >= joined_at", name="left_after_join"),
    )

    session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohort_sessions.id", ondelete="CASCADE")
    )
    # Index: a user's attendance (personal-data export and erasure).
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Empty while the person is still in the room (or the leave event was lost).
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessionFeedback(IdMixin, TimestampMixin, TenantMixin, Base):
    """What one student thinks of one lecture (#437): a rating and a few words.

    Instructors never see whose it is; admins do.
    """

    __tablename__ = "session_feedback"
    __table_args__ = (
        UniqueConstraint("session_id", "user_id"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
    )

    session_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohort_sessions.id", ondelete="CASCADE")
    )
    # Index: a user's answers (personal-data export and erasure).
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # 1 (bad) to 5 (very good).
    rating: Mapped[int] = mapped_column(SmallInteger)
    # Plain text; empty when they gave only a rating.
    comment: Mapped[str] = mapped_column(Text, default="")
