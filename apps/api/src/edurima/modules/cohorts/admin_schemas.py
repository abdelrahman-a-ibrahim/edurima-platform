"""Request and response bodies for admin cohort management (#113)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import AfterValidator, AwareDatetime, BaseModel, EmailStr, Field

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
    """A course row (cohort picker and the courses list)."""

    id: UUID
    slug: str
    kind: str = "live"
    title_en: str
    title_ar: str
    status: str
    price_egp_minor: int
    price_usd_minor: int
    # How many cohorts use it (courses with cohorts can't change kind).
    cohort_count: int = 0
    # "young": sold in Edurima NextGen; it follows the young profile (#370).
    audience: str = "adult"


Summary = Annotated[str, Field(max_length=300)]
Description = Annotated[str, Field(max_length=20_000)]


class AdminCourseIn(BaseModel):
    """A new course; prices in minor units (piasters / cents)."""

    slug: Slug
    kind: Literal["live", "workshop", "recorded"] = "live"
    title_en: Name
    title_ar: Name
    summary_en: Summary = ""
    summary_ar: Summary = ""
    description_en: Description = ""
    description_ar: Description = ""
    teaching_language: Literal["ar", "en", "mixed"] = "ar"
    price_egp_minor: Money
    price_usd_minor: Money
    status: Literal["draft", "published", "archived"] = "draft"
    # Its videos play only in our apps (#170).
    app_only: bool = False


class AdminCoursePatch(BaseModel):
    """Changes to a course; omitted fields stay as they are."""

    slug: Slug | None = None
    kind: Literal["live", "workshop", "recorded"] | None = None
    title_en: Name | None = None
    title_ar: Name | None = None
    summary_en: Summary | None = None
    summary_ar: Summary | None = None
    description_en: Description | None = None
    description_ar: Description | None = None
    teaching_language: Literal["ar", "en", "mixed"] | None = None
    price_egp_minor: Money | None = None
    price_usd_minor: Money | None = None
    status: Literal["draft", "published", "archived"] | None = None
    app_only: bool | None = None


class AdminCourseDetailOut(AdminCourseOut):
    """Everything about a course (the edit page)."""

    summary_en: str
    summary_ar: str
    description_en: str
    description_ar: str
    teaching_language: str
    app_only: bool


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


class AdminEarlyPriceIn(BaseModel):
    """A lower price for a group until a moment (#485)."""

    price_egp_minor: Annotated[int, Field(gt=0, le=100_000_000)]
    # Empty: the price in dollars stays the normal one.
    price_usd_minor: Annotated[int, Field(gt=0, le=100_000_000)] | None = None
    until: AwareDatetime


class AdminEarlyPriceOut(BaseModel):
    """The early price that is set; ``active``: it counts now."""

    price_egp_minor: int
    price_usd_minor: int | None
    until: datetime
    active: bool


class AdminCohortCopyIn(BaseModel):
    """What differs in a copy of a group; the rest comes from the original (#447)."""

    slug: Slug
    name_en: Name
    name_ar: Name
    starts_on: date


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
    # A private recording is attached (#163).
    has_recording: bool = False


class AdminAttendanceOut(BaseModel):
    """One person in a lecture's attendance report (#176).

    Enrolled students are listed even when absent (``attended`` false, no
    times). Others who joined (staff, former students) have ``enrolled`` false.
    """

    user_id: UUID
    name: str
    email: str
    enrolled: bool
    attended: bool
    first_joined_at: datetime | None = None
    last_left_at: datetime | None = None
    minutes: int = 0
    joins: int = 0
    # Two devices in the room at once: possible account sharing.
    overlapping: bool = False
    in_room: bool = False


class AdminRecordingUploadOut(BaseModel):
    """A presigned upload for one lecture recording (#163).

    The browser sends ``PUT url`` with ``headers`` and the MP4 file as the body,
    then confirms with ``PUT /admin/sessions/{id}/recording`` and ``key``.
    """

    key: str
    url: str
    headers: dict[str, str]
    expires_at: datetime


class AdminRecordingIn(BaseModel):
    """Attach an uploaded recording to its lecture."""

    key: Annotated[str, Field(min_length=1, max_length=300)]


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


class AdminInstructorOut(BaseModel):
    """An instructor assigned to a cohort (#255)."""

    user_id: UUID
    email: str
    full_name: str


class AdminInstructorIn(BaseModel):
    """Assign an instructor by the email of their account (role must be instructor)."""

    email: EmailStr


class AdminCohortDetailOut(AdminCohortOut):
    """A cohort with its lectures and instructors (the edit page)."""

    sessions: list[AdminSessionOut]
    instructors: list[AdminInstructorOut]
    # Null while no early price is set (#485).
    early: AdminEarlyPriceOut | None
