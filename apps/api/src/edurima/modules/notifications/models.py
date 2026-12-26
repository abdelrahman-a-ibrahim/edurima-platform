"""Where the team reads its own emails (#474)."""

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

LOCALES = ("en", "ar")


class TeamInbox(IdMixin, TimestampMixin, TenantMixin, Base):
    """The academy's own address. Without a row nobody gets the team's emails."""

    __tablename__ = "team_inboxes"
    __table_args__ = (one_of("locale", LOCALES, "locale"), UniqueConstraint("tenant_id"))

    email: Mapped[str] = mapped_column(String(254))
    # The language of the emails, whatever language an admin reads the panel in.
    locale: Mapped[str] = mapped_column(String(2))
