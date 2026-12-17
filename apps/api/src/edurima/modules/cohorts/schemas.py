"""Response bodies for the public catalog of cohorts."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


class Money(BaseModel):
    """Prices in minor units (piasters / cents); the client formats them."""

    egp_minor: int
    usd_minor: int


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
    price: Money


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


class CohortPageOut(BaseModel):
    """A page of catalog cards plus the cursor for the next page."""

    items: list[CohortSummaryOut]
    next_cursor: str | None
