"""Organisations and their agreements (#381)."""

from datetime import date
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import CaseInsensitiveText, one_of

ORG_TYPES = ("school", "university", "company")
# draft: nobody gets access yet. active: access from the first day to the last.
# ended: we stopped it before its last day. The dates decide the rest.
AGREEMENT_STATUSES = ("draft", "active", "ended")


class Organisation(IdMixin, TimestampMixin, TenantMixin, Base):
    """A customer that brings its own students or staff.

    Not a tenant: it lives inside our platform, next to our other students.
    """

    __tablename__ = "organisations"
    __table_args__ = (one_of("org_type", ORG_TYPES, "org_type"),)

    name: Mapped[str] = mapped_column(String(160))
    org_type: Mapped[str] = mapped_column(String(12))
    # Who we talk to. They get no access from this: members are another matter (#382).
    contact_name: Mapped[str] = mapped_column(String(120), default="")
    contact_email: Mapped[str | None] = mapped_column(CaseInsensitiveText)
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    # For us only.
    notes: Mapped[str] = mapped_column(Text, default="")
    # Kept for the history, out of the list.
    archived: Mapped[bool] = mapped_column(default=False)


class Agreement(IdMixin, TimestampMixin, TenantMixin, Base):
    """Which courses, for how many students, from when to when."""

    __tablename__ = "agreements"
    __table_args__ = (
        one_of("status", AGREEMENT_STATUSES, "status"),
        CheckConstraint("seats > 0", name="seats_positive"),
        CheckConstraint("ends_on >= starts_on", name="dates_in_order"),
    )

    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    # E.g. "Grades 7 to 9, 2026/27".
    title: Mapped[str] = mapped_column(String(160))
    seats: Mapped[int]
    # Both days count, in Cairo.
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8), default="draft")
    # Price, payment dates and anything else we agreed. For us only.
    notes: Mapped[str] = mapped_column(Text, default="")


class AgreementCourse(IdMixin, TimestampMixin, TenantMixin, Base):
    """One course of an agreement."""

    __tablename__ = "agreement_courses"
    __table_args__ = (UniqueConstraint("agreement_id", "course_id"),)

    agreement_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agreements.id", ondelete="CASCADE")
    )
    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), index=True
    )
