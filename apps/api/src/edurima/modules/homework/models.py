"""Homework, what each student handed in, and its files (#456)."""

from datetime import date, datetime
from typing import Literal, get_args
from uuid import UUID

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

# handed_in: waits for the instructor. again: the student may hand in once more.
WorkStatus = Literal["handed_in", "accepted", "again"]
# refused: a virus, or not the file that was announced; its contents are deleted.
FileStatus = Literal["scanning", "clean", "refused"]


class Homework(IdMixin, TimestampMixin, TenantMixin, Base):
    """What an instructor asks the students of one group to do.

    The id is chosen by the author's browser, so sending it twice is one homework.
    """

    __tablename__ = "homework"

    cohort_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    # Plain text; readers never see it as HTML.
    body: Mapped[str] = mapped_column(Text)
    # Open until the end of this day in the group's time zone.
    last_day: Mapped[date] = mapped_column(Date)


class HomeworkWork(IdMixin, TimestampMixin, TenantMixin, Base):
    """What one student handed in, and the instructor's answer."""

    __tablename__ = "homework_works"
    __table_args__ = (
        UniqueConstraint("homework_id", "user_id"),
        one_of("status", get_args(WorkStatus), "status"),
    )

    homework_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("homework.id", ondelete="CASCADE")
    )
    # Index: a student's own work (dashboard, personal-data export and erasure).
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text, default="")
    links: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status: Mapped[WorkStatus] = mapped_column(String(12), default="handed_in", index=True)
    # Changes with every change by the student: an answer names the version it is about.
    handed_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The last answer; it stays visible while the student works on the next version.
    comment: Mapped[str] = mapped_column(Text, default="")
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    answered_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class HomeworkFile(IdMixin, TimestampMixin, TenantMixin, Base):
    """A file a student adds to their work, possibly before handing it in."""

    __tablename__ = "homework_files"
    __table_args__ = (one_of("status", get_args(FileStatus), "status"),)

    homework_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("homework.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # The student's own name for it, used for the download.
    name: Mapped[str] = mapped_column(String(200))
    key: Mapped[str] = mapped_column(String(300), unique=True)
    bytes: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[FileStatus] = mapped_column(String(12), default="scanning")
    # The version that was scanned: an upload address works for a few more minutes.
    etag: Mapped[str] = mapped_column(String(200), default="")
