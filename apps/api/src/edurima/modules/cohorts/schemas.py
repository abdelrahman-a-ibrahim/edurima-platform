"""Response bodies for the public catalog of cohorts."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel

from edurima.modules.catalog.schemas import SeriesBadgeOut


class Money(BaseModel):
    """Prices in minor units (piasters / cents); the client formats them."""

    egp_minor: int
    usd_minor: int


class EarlyPriceOut(BaseModel):
    """A lower price that counts now (#485): until when, and the price after it."""

    until: datetime
    regular: Money


class CohortSummaryOut(BaseModel):
    """One cohort card in the catalog."""

    # Needed by checkout (POST /checkout takes the cohort id).
    id: UUID
    slug: str
    name_en: str
    name_ar: str
    course_slug: str
    course_title_en: str
    course_title_ar: str
    # Product kind of the course: "live" (several lectures) or "workshop" (one event).
    kind: str
    # "young": for ages 9 to 17 (#370).
    audience: str
    summary_en: str
    summary_ar: str
    teaching_language: str
    status: str
    starts_on: date
    timezone: str
    seat_limit: int
    seats_left: int
    # Booking closes an hour before the first lecture; None = no lectures yet.
    booking_closes_at: datetime | None
    # What a place costs now; ``early`` says that this is an early price.
    price: Money
    early: EarlyPriceOut | None
    # Null when the course is in no series on sale (#325).
    series: SeriesBadgeOut | None


class SessionOut(BaseModel):
    """A scheduled session (times in UTC; the web app converts to local time)."""

    position: int
    title_en: str
    title_ar: str
    starts_at: datetime
    duration_minutes: int


class CohortDetailOut(CohortSummaryOut):
    """Everything the cohort page shows."""

    description_en: str
    description_ar: str
    sessions: list[SessionOut]


class SeriesOut(BaseModel):
    """A series card: courses of one topic, sold one by one or together (#325)."""

    id: UUID
    slug: str
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str
    course_count: int
    # Price of the full series, and of its courses bought one by one.
    price: Money
    separate_price: Money
    # False while one of the courses can't be bought (no open group, no lessons).
    available: bool


class SeriesCourseOut(BaseModel):
    """One course of a series, in order."""

    id: UUID
    slug: str
    kind: str
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str
    level_en: str
    level_ar: str
    # The course alone; for a live course, its cheapest group open for booking.
    price: Money
    available: bool
    # Listed groups of a live course or workshop; empty for a recorded course.
    groups: list[CohortSummaryOut]


class SeriesDetailOut(SeriesOut):
    """The series page."""

    description_en: str
    description_ar: str
    courses: list[SeriesCourseOut]


class MySeriesCourseOut(BaseModel):
    """One course of a series on "My learning" (#328)."""

    id: UUID
    slug: str
    kind: str
    title_en: str
    title_ar: str
    level_en: str
    level_ar: str
    owned: bool
    # Lessons completed, or lectures that took place.
    percent: int
    # The student's groups of a live course; empty for a recorded one.
    cohort_ids: list[UUID]
    # Missing courses only: whether it can be bought now, and in which group.
    on_sale: bool
    group_slug: str | None


class MySeriesOut(BaseModel):
    """A series the student has at least one course of."""

    id: UUID
    slug: str
    title_en: str
    title_ar: str
    # Whether the rest can be bought together.
    on_sale: bool
    # Over every course of the series, the missing ones included.
    percent: int
    # First course the student has and hasn't finished.
    next_course_id: UUID | None
    courses: list[MySeriesCourseOut]


class CohortPageOut(BaseModel):
    """A page of catalog cards plus the cursor for the next page."""

    items: list[CohortSummaryOut]
    next_cursor: str | None
