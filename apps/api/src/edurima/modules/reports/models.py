"""The guardian's weekly email: on or off, and the last one (#378)."""

from datetime import date
from uuid import UUID

from sqlalchemy import Date, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin


class WeeklyEmail(IdMixin, TimestampMixin, TenantMixin, Base):
    """One guardian's weekly email. No row means on, and never sent."""

    __tablename__ = "weekly_emails"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    wanted: Mapped[bool] = mapped_column(default=True)
    # The Saturday of the last week that was looked at, so each week is sent once.
    last_week: Mapped[date | None] = mapped_column(Date)
