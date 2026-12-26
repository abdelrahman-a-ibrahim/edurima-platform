"""Cohort background work: reminders, waitlist offers, group alerts, schedule changes.

Session reminders go out 24 hours and 1 hour before each lecture.

Runs every minute (one worker at a time), so the 1-hour email leaves on time.
For each upcoming session and each enrolled student it enqueues one email job
with a dedupe key, so every student gets each reminder exactly once no matter
how often this runs. A student whose payment is confirmed late still gets the
reminder; the email states the real time left, not "1 hour".
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.jobs import enqueue_job
from edurima.core.queue.registry import periodic_task
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts import alerts, changes, launches, recordings, service
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.learning.service import list_cohort_members

# (kind, how long before the start it becomes due)
REMINDERS = (("24h", timedelta(hours=24)), ("1h", timedelta(hours=1)))


@periodic_task("cohorts.session_reminders", every_seconds=60)
async def send_session_reminders(session: AsyncSession) -> int:
    """Enqueue due reminder emails; return how many reminders were considered."""
    now = datetime.now(UTC)
    settings = get_settings()
    # Upcoming scheduled sessions in the next 24 hours, with their cohort.
    rows = (
        await session.execute(
            select(CohortSession, Cohort)
            .join(Cohort, Cohort.id == CohortSession.cohort_id)
            .where(
                CohortSession.tenant_id == current_tenant(),
                CohortSession.status == "scheduled",
                CohortSession.starts_at > now,
                CohortSession.starts_at <= now + timedelta(hours=24),
            )
        )
    ).all()

    # Course titles, so the email names the course as well as the group.
    courses = await get_courses(session, {cohort.course_id for _, cohort in rows})

    considered = 0
    for s, cohort in rows:
        until_start = s.starts_at - now
        # The most specific reminder that is due (1h beats 24h).
        kind = next(k for k, lead in reversed(REMINDERS) if until_start <= lead)
        course = courses[cohort.course_id]
        members = await list_cohort_members(session, cohort.id)
        contacts = await get_user_contacts(session, set(members))
        for user_id in members:
            contact = contacts.get(user_id)
            if contact is None:
                continue
            considered += 1
            await enqueue_job(
                session,
                "notifications.send_session_reminder",
                {
                    "email": contact.email,
                    "name": contact.full_name,
                    "locale": contact.locale,
                    "kind": kind,
                    "session_title": s.title_ar if contact.locale == "ar" else s.title_en,
                    "course_title": course.title_ar if contact.locale == "ar" else course.title_en,
                    "cohort_starts_on": cohort.starts_on.isoformat(),
                    "cohort_name": cohort.name_ar if contact.locale == "ar" else cohort.name_en,
                    "starts_at": s.starts_at.isoformat(),
                    "timezone": cohort.timezone,
                    "link": f"{settings.web_base_url}/{contact.locale}/dashboard",
                },
                tenant_id=current_tenant(),
                # One reminder of each kind per student per start time: a lecture
                # that moved is reminded again for its new time (#423).
                dedupe_key=f"reminder:{kind}:{s.id}:{user_id}:{int(s.starts_at.timestamp())}",
            )
    return considered


@periodic_task("cohorts.waitlist_offers", every_seconds=60)
async def process_waitlist_offers(session: AsyncSession) -> int:
    """Expire offers past their deadline and offer free seats to waiting students.

    An expired offer's seat goes to the next student in line (or back on sale).
    Free seats in an open cohort with a queue appear when an admin raises the
    seat limit; they go to waiting students before anyone else can buy them.
    Returns how many offers changed.
    """
    expired = await service.expire_waitlist_offers(session)
    return expired + await service.offer_free_seats(session)


@periodic_task("cohorts.group_alerts", every_seconds=300)
async def send_group_alerts(session: AsyncSession) -> int:
    """Tell people who asked that a course has a group open for booking (#371).

    Every five minutes: an admin who opens a group by mistake has a moment to close it.
    """
    return await alerts.send_due(session)


@periodic_task("cohorts.launch_alerts", every_seconds=300)
async def send_launch_alerts(session: AsyncSession) -> int:
    """Tell people who asked that live courses, workshops or another product opened (#454)."""
    return await launches.send_due(session)


@periodic_task("cohorts.schedule_changes", every_seconds=60)
async def send_schedule_changes(session: AsyncSession) -> int:
    """Email groups whose lectures moved, were cancelled or were added (#423)."""
    return await changes.announce(session)


@periodic_task("cohorts.recording_news", every_seconds=60)
async def send_recording_news(session: AsyncSession) -> int:
    """Tell students that the recording of a lecture can be watched (#455)."""
    return await recordings.announce(session)
