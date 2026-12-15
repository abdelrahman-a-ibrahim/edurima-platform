"""Request and response bodies for admin cohort management (#113)."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field

# Cohort URL part: lowercase letters, digits and dashes (e.g. kubernetes-jan-2027).
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=80)]
Name = Annotated[str, Field(min_length=1, max_length=160)]
Money = Annotated[int, Field(ge=0, le=100_000_000)]


def _known_timezone(value: str) -> str:
    """Accept only IANA time zones (e.g. Africa/Cairo, Asia/Riyadh)."""
    if value not in available_timezones():
        raise ValueError("Unknown time zone.")
    return value


TimeZone = Annotated[str, AfterValidator(_known_timezone)]


class AdminCourseOut(BaseModel):
    """A course to pick when creating a cohort."""

    id: UUID
    slug: str
    title_en: str
    title_ar: str
    status: str
    price_egp_minor: int
    price_usd_minor: int


class AdminCohortIn(BaseModel):
    """A new cohort (created as a draft)."""

    course_id: UUID
    slug: Slug
    name_en: Name
    name_ar: Name
    starts_on: date
    timezone: TimeZone = "Africa/Cairo"
    seat_limit: Annotated[int, Field(ge=1, le=5000)]
    # Empty = use the course price.
    price_egp_minor: Money | None = None
    price_usd_minor: Money | None = None


class AdminCohortPatch(BaseModel):
    """Changes to a cohort; omitted fields stay as they are."""

    course_id: UUID | None = None
    slug: Slug | None = None
    name_en: Name | None = None
    name_ar: Name | None = None
    starts_on: date | None = None
    timezone: TimeZone | None = None
    seat_limit: Annotated[int, Field(ge=1, le=5000)] | None = None
    price_egp_minor: Money | None = None
    price_usd_minor: Money | None = None
    status: str | None = None


class AdminSessionIn(BaseModel):
    """A new lecture. ``starts_at`` must include its UTC offset."""

    title_en: Name
    title_ar: Name
    starts_at: AwareDatetime
    duration_minutes: Annotated[int, Field(ge=15, le=600)] = 120


class AdminSessionPatch(BaseModel):
    """Changes to an upcoming lecture, or ``status: "cancelled"``."""

    title_en: Name | None = None
    title_ar: Name | None = None
    starts_at: AwareDatetime | None = None
    duration_minutes: Annotated[int, Field(ge=15, le=600)] | None = None
    status: Annotated[str, Field(pattern="^cancelled$")] | None = None


class AdminSessionOut(BaseModel):
    """A lecture as the admin sees it."""

    id: UUID
    position: int
    title_en: str
    title_ar: str
    starts_at: datetime
    duration_minutes: int
    status: str


class AdminCohortOut(BaseModel):
    """A cohort row in the admin list."""

    id: UUID
    course_id: UUID
    course_title_en: str
    course_title_ar: str
    slug: str
    name_en: str
    name_ar: str
    status: str
    starts_on: date
    timezone: str
    seat_limit: int
    seats_taken: int
    price_egp_minor: int | None
    price_usd_minor: int | None
    session_count: int


class AdminCohortDetailOut(AdminCohortOut):
    """A cohort with its lectures (the edit page)."""

    sessions: list[AdminSessionOut]
