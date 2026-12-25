"""Courses: the products Edurima sells.

Kinds (see ``docs/glossary.md``): ``live`` courses with several lectures, ``workshop``
for a one-time short live event, and ``recorded`` self-paced courses (phase 2).
Live courses and workshops are sold as cohorts.

A ``Series`` groups courses of one topic, of any kind ("Kubernetes", levels 1 and 2).
Each course can still be bought alone; the full series has its own price (#323).

All student-facing text is stored in English and Arabic. Prices are integers in
minor units (piasters for EGP, cents for USD): never floats, so money is exact.
"""

from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

COURSE_KINDS = ("live", "recorded", "workshop")
# Kinds that run as cohorts with scheduled live lectures.
LIVE_KINDS = ("live", "workshop")
COURSE_STATUSES = ("draft", "published", "archived")
# "young": sold in Edurima NextGen, for ages 9 to 17 (#369); never in the adults' catalog.
AUDIENCES = ("adult", "young")
# What a young course teaches; the pages list them apart.
YOUNG_SUBJECTS = ("programming", "ai")
YOUNGEST, OLDEST = 9, 17


class Course(IdMixin, TimestampMixin, TenantMixin, Base):
    """A course offered by the academy, e.g. "Kubernetes in Production"."""

    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        one_of("kind", COURSE_KINDS, "kind"),
        one_of("status", COURSE_STATUSES, "status"),
        one_of("audience", AUDIENCES, "audience"),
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
    # Its videos play only in our apps, where recording is blocked (#170).
    app_only: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # Follows the course's young profile: "young" exactly while it has one (#370).
    audience: Mapped[str] = mapped_column(String(8), default="adult", server_default="adult")
    # Object-storage key of the cover image (served through signed/CDN URLs).
    cover_image_key: Mapped[str | None] = mapped_column(String(300))


class YoungProfile(IdMixin, TimestampMixin, TenantMixin, Base):
    """What parents and students ask about a course for ages 9 to 17 (#370)."""

    __tablename__ = "course_young_profiles"
    __table_args__ = (
        UniqueConstraint("course_id"),
        one_of("subject", YOUNG_SUBJECTS, "subject"),
        CheckConstraint(
            f"age_min >= {YOUNGEST} AND age_max <= {OLDEST} AND age_min <= age_max", name="ages"
        ),
    )

    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE")
    )
    subject: Mapped[str] = mapped_column(String(16))
    # Both ages are included.
    age_min: Mapped[int] = mapped_column(Integer)
    age_max: Mapped[int] = mapped_column(Integer)
    # Also listed in the secondary school track.
    secondary: Mapped[bool] = mapped_column(default=False)
    # Place in the lists: lowest first.
    position: Mapped[int] = mapped_column(Integer, default=0)
    # What the student must know or have before the course.
    needs_en: Mapped[str] = mapped_column(String(500), default="")
    needs_ar: Mapped[str] = mapped_column(String(500), default="")
    # What the student has built by the end.
    project_en: Mapped[str] = mapped_column(String(500), default="")
    project_ar: Mapped[str] = mapped_column(String(500), default="")


class CourseUnit(IdMixin, TimestampMixin, TenantMixin, Base):
    """One unit of a course's curriculum, shown on its page before anyone buys (#370)."""

    __tablename__ = "course_units"
    __table_args__ = (
        UniqueConstraint("course_id", "position"),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    title_en: Mapped[str] = mapped_column(String(160))
    title_ar: Mapped[str] = mapped_column(String(160))
    # What the student learns, in a few sentences.
    body_en: Mapped[str] = mapped_column(Text, default="")
    body_ar: Mapped[str] = mapped_column(Text, default="")


class Series(IdMixin, TimestampMixin, TenantMixin, Base):
    """Courses of one topic, sold one by one or together (#323)."""

    __tablename__ = "series"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        one_of("status", COURSE_STATUSES, "status"),
        CheckConstraint("price_egp_minor >= 0 AND price_usd_minor >= 0", name="price_non_negative"),
    )

    slug: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16), default="draft")
    title_en: Mapped[str] = mapped_column(String(160))
    title_ar: Mapped[str] = mapped_column(String(160))
    summary_en: Mapped[str] = mapped_column(String(300), default="")
    summary_ar: Mapped[str] = mapped_column(String(300), default="")
    description_en: Mapped[str] = mapped_column(Text, default="")
    description_ar: Mapped[str] = mapped_column(Text, default="")
    # Price of the full series; every course keeps its own price.
    price_egp_minor: Mapped[int] = mapped_column(Integer, default=0)
    price_usd_minor: Mapped[int] = mapped_column(Integer, default=0)


class SeriesCourse(IdMixin, TimestampMixin, TenantMixin, Base):
    """One course's place in its series."""

    __tablename__ = "series_courses"
    __table_args__ = (
        # A course belongs to one series at most.
        UniqueConstraint("course_id"),
        # Checked at commit, so courses can swap places.
        UniqueConstraint("series_id", "position", deferrable=True, initially="DEFERRED"),
        CheckConstraint("position >= 1", name="position_positive"),
    )

    series_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE")
    )
    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT")
    )
    position: Mapped[int] = mapped_column(Integer)
    # "Level 1"; empty when the order says enough.
    level_en: Mapped[str] = mapped_column(String(80), default="")
    level_ar: Mapped[str] = mapped_column(String(80), default="")
