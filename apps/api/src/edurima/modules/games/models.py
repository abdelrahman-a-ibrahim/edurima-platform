"""Games for ages 9 to 17 (#406)."""

from sqlalchemy import CheckConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

# The two sections, the same subjects as NextGen courses.
GAME_SUBJECTS = ("programming", "ai")


class Game(IdMixin, TimestampMixin, TenantMixin, Base):
    """A game that runs in the browser: its texts, who it is for, and its file."""

    __tablename__ = "games"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        one_of("subject", GAME_SUBJECTS, "subject"),
        CheckConstraint("age_min >= 9 AND age_max <= 17 AND age_min <= age_max", name="ages"),
    )

    slug: Mapped[str] = mapped_column(String(80))
    subject: Mapped[str] = mapped_column(String(16))
    # Both ages are included.
    age_min: Mapped[int] = mapped_column(Integer)
    age_max: Mapped[int] = mapped_column(Integer)
    # Also listed in the secondary school track.
    secondary: Mapped[bool] = mapped_column(default=False)
    # Place in the lists: lowest first.
    position: Mapped[int] = mapped_column(Integer, default=0)
    title_en: Mapped[str] = mapped_column(String(160))
    title_ar: Mapped[str] = mapped_column(String(160))
    summary_en: Mapped[str] = mapped_column(String(300), default="")
    summary_ar: Mapped[str] = mapped_column(String(300), default="")
    # How to play, shown next to the game.
    how_en: Mapped[str] = mapped_column(Text, default="")
    how_ar: Mapped[str] = mapped_column(Text, default="")
    # Visitors see it only when it is published.
    published: Mapped[bool] = mapped_column(default=False)
    # The HTML file in private storage; every upload gets a new key. Null until the first one.
    file_key: Mapped[str | None] = mapped_column(String(300))
    file_name: Mapped[str] = mapped_column(String(200), default="")
    file_bytes: Mapped[int] = mapped_column(Integer, default=0)
