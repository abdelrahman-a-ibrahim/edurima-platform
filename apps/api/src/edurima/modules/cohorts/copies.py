"""Copy a group with its lectures, to run the course again (#447). Internal to cohorts.

Only the plan is copied: names of the lectures, their length, their day and local
time, seats, prices and instructors. Nothing that belongs to the students of the
first group: no attendance, recordings, files, messages or feedback.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts import admin
from edurima.modules.cohorts.models import Cohort, CohortInstructor, CohortSession


def move(starts_at: datetime, days: int, timezone: str) -> datetime:
    """The same local time ``days`` later, also when daylight saving time changes."""
    zone = ZoneInfo(timezone)
    # Adding days to a local time keeps the clock; the offset follows the new day.
    return (starts_at.astimezone(zone) + timedelta(days=days)).astimezone(UTC)


async def copy_cohort(
    session: AsyncSession,
    source: Cohort,
    *,
    starts_on: date,
    slug: str,
    name_en: str,
    name_ar: str,
    instructor_ids: Iterable[UUID],
) -> Cohort:
    """Make a draft from ``source`` that starts on ``starts_on``.

    Every lecture moves by the days between the two start dates. Cancelled ones
    are left out.

    Raises:
        BadRequestError: The new start is in the past (``reason`` "past_date").
        ConflictError: Another group has this address (``reason`` "slug_taken").
    """
    if starts_on < datetime.now(ZoneInfo(source.timezone)).date():
        raise BadRequestError("The start date is in the past.", reason="past_date")
    copy = await admin.create_cohort(
        session,
        course_id=source.course_id,
        slug=slug,
        name_en=name_en,
        name_ar=name_ar,
        starts_on=starts_on,
        timezone=source.timezone,
        seat_limit=source.seat_limit,
        price_egp_minor=source.price_egp_minor,
        price_usd_minor=source.price_usd_minor,
    )
    days = (starts_on - source.starts_on).days
    lectures = [
        x for x in await admin.list_session_rows(session, source.id) if x.status != "cancelled"
    ]
    session.add_all(
        CohortSession(
            tenant_id=current_tenant(),
            cohort_id=copy.id,
            position=position,
            title_en=lecture.title_en,
            title_ar=lecture.title_ar,
            starts_at=move(lecture.starts_at, days, source.timezone),
            duration_minutes=lecture.duration_minutes,
            status="scheduled",
            room_name=admin.new_room_name(),
        )
        for position, lecture in enumerate(lectures, start=1)
    )
    session.add_all(
        CohortInstructor(tenant_id=current_tenant(), cohort_id=copy.id, user_id=user_id)
        for user_id in instructor_ids
    )
    await session.flush()
    return copy
