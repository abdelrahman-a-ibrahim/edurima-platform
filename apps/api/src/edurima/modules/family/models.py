"""Young students, and the record of what their guardians agreed to (#373)."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

ACTIONS = ("given", "withdrawn")


class YoungStudent(IdMixin, TimestampMixin, TenantMixin, Base):
    """A student's birth date. We ask only students of the section; the row stays at 18."""

    __tablename__ = "young_students"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    birth_date: Mapped[date] = mapped_column(Date)
    # When the 18th birthday was handled (#412): the guardian got their email once.
    grown_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConsentRecord(IdMixin, TimestampMixin, TenantMixin, Base):
    """One time a guardian agreed, or took it back.

    Rows are only added, never changed: together they show who agreed, when, and
    to which text. The last row of a student is the answer that counts.
    """

    __tablename__ = "guardian_consents"
    __table_args__ = (
        one_of("action", ACTIONS, "action"),
        Index("ix_guardian_consents_student_id", "student_id", "id"),
    )

    student_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    guardian_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(10))
    # Which text, and in which language it was read.
    text_version: Mapped[str] = mapped_column(String(20))
    locale: Mapped[str] = mapped_column(String(2))
    ip_address: Mapped[str | None] = mapped_column(String(64))
