"""Courses: the products Edurima sells.

Kinds (see ``docs/glossary.md``): ``live`` courses with several lectures, ``workshop``
for a one-time short live event, and ``recorded`` self-paced courses (phase 2).
Live courses and workshops are sold as cohorts.

All student-facing text is stored in English and Arabic. Prices are integers in
minor units (piasters for EGP, cents for USD): never floats, so money is exact.
"""

from sqlalchemy import CheckConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

COURSE_KINDS = ("live", "recorded", "workshop")
# Kinds that run as cohorts with scheduled live lectures.
LIVE_KINDS = ("live", "workshop")
COURSE_STATUSES = ("draft", "published", "archived")


class Course(IdMixin, TimestampMixin, TenantMixin, Base):
    """A course offered by the academy, e.g. "Kubernetes in Production"."""

    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        one_of("kind", COURSE_KINDS, "kind"),
        one_of("status", COURSE_STATUSES, "status"),
        one_of("teaching_language", ("en", "ar", "mixed"), "teaching_language"),
        CheckConstraint("price_egp_minor >= 0 AND price_usd_minor >= 0", name="price_non_negative"),
    )

    # URL identifier, e.g. "kubernetes-in-production".
    slug: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(16), default="live")
    status: Mapped[str] = mapped_column(String(16), default="draft")
    title_en: Mapped[str] = mapped_column(String(160))
    title_ar: Mapped[str] = mapped_column(String(160))
    summary_en: Mapped[str] = mapped_column(String(300), default="")
    summary_ar: Mapped[str] = mapped_column(String(300), default="")
    # Long description (Markdown) for the course page.
    description_en: Mapped[str] = mapped_column(Text, default="")
    description_ar: Mapped[str] = mapped_column(Text, default="")
    teaching_language: Mapped[str] = mapped_column(String(5), default="ar")
    # Default prices; a cohort can override them.
    price_egp_minor: Mapped[int] = mapped_column(Integer, default=0)
    price_usd_minor: Mapped[int] = mapped_column(Integer, default=0)
    # Object-storage key of the cover image (served through signed/CDN URLs).
    cover_image_key: Mapped[str | None] = mapped_column(String(300))
