"""What was earned, who appears on the board and as what, and the point values (#377)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

ENTRY_KINDS = ("lecture", "lesson", "exercise")


class PointEntry(IdMixin, TimestampMixin, TenantMixin, Base):
    """Points for one thing a student did. Rows are only added."""

    __tablename__ = "point_entries"
    __table_args__ = (
        one_of("kind", ENTRY_KINDS, "kind"),
        CheckConstraint("points > 0", name="points_positive"),
        # The rule "each thing counts once" lives here, not in the code.
        UniqueConstraint("user_id", "kind", "source_id"),
        # The board adds up one week.
        Index("ix_point_entries_week", "tenant_id", "earned_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(10))
    # The lecture, lesson or exercise. No foreign key: the points stay if it is deleted.
    source_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True))
    points: Mapped[int] = mapped_column(Integer)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PointProfile(IdMixin, TimestampMixin, TenantMixin, Base):
    """The nickname a student has on the board, and whether they are on it."""

    __tablename__ = "point_profiles"
    __table_args__ = (UniqueConstraint("tenant_id", "nick_word", "nick_number"),)

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    # A key of ``nicknames.WORDS`` and a number: nobody types a nickname, so
    # none can hold a real name or an insult.
    nick_word: Mapped[str] = mapped_column(String(20))
    nick_number: Mapped[int] = mapped_column(Integer)
    # The student's own choice, and the guardian's, which goes first.
    on_board: Mapped[bool] = mapped_column(default=True)
    guardian_allows: Mapped[bool] = mapped_column(default=True)


class PointSettings(IdMixin, TimestampMixin, TenantMixin, Base):
    """What each thing is worth. Without a row the defaults below count."""

    __tablename__ = "point_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id"),
        CheckConstraint(
            "lecture BETWEEN 0 AND 100 AND lesson BETWEEN 0 AND 100 AND exercise BETWEEN 0 AND 100",
            name="range",
        ),
    )

    # Off: nothing is earned and the board is hidden.
    enabled: Mapped[bool] = mapped_column(default=True)
    lecture: Mapped[int] = mapped_column(Integer, default=10)
    lesson: Mapped[int] = mapped_column(Integer, default=5)
    # A full mark; a part of it for a part of the questions.
    exercise: Mapped[int] = mapped_column(Integer, default=10)
