"""The email that a lecture's recording can be watched (#455). Internal to cohorts.

Attaching the first recording marks the lecture; a periodic task tells the group
a little later, so an admin who attached the wrong file has a moment to take it back.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import active_users, get_readers
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.learning.service import list_cohort_members

# Time to notice a wrong file.
WAIT = timedelta(minutes=10)
# Later than this after the lecture, a recording is housekeeping, not news.
NEWS_FOR = timedelta(days=30)


async def announce(session: AsyncSession, now: datetime | None = None) -> int:
    """Email the students of every lecture with news; return how many emails were enqueued."""
    now = now or datetime.now(UTC)
    # Rows an admin is editing right now are skipped; the next run sees the result.
    rows = (
        await session.execute(
            select(CohortSession, Cohort)
            .join(Cohort, Cohort.id == CohortSession.cohort_id)
            .where(
                CohortSession.tenant_id == current_tenant(),
                CohortSession.recording_news_at <= now - WAIT,
            )
            .order_by(CohortSession.starts_at)
            .with_for_update(of=CohortSession, skip_locked=True)
        )
    ).all()

    sent = 0
    for lecture, cohort in rows:
        lecture.recording_news_at = None
        if lecture.recording_key and lecture.starts_at > now - NEWS_FOR:
            sent += await _email_group(session, lecture, cohort)
    await session.flush()
    return sent


async def _email_group(session: AsyncSession, lecture: CohortSession, cohort: Cohort) -> int:
    """One email per student who can watch it now."""
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    members = await active_users(session, set(await list_cohort_members(session, cohort.id)))
    readers = await get_readers(session, members)
    base = get_settings().web_base_url
    for user_id, reader in readers.items():
        arabic = reader.locale == "ar"
        # A recording opens only for its student: a guardian goes to the family page.
        page = f"family/{user_id}" if reader.student else f"recordings/{lecture.id}"
        await enqueue_job(
            session,
            "notifications.send_recording_available",
            {
                "user_id": str(user_id),
                "email": reader.email,
                "name": reader.name,
                "locale": reader.locale,
                "student": reader.student,
                "session_title": lecture.title_ar if arabic else lecture.title_en,
                "course_title": course.title_ar if arabic else course.title_en,
                "cohort_name": cohort.name_ar if arabic else cohort.name_en,
                "cohort_starts_on": cohort.starts_on.isoformat(),
                "link": f"{base}/{reader.locale}/{page}",
            },
            tenant_id=current_tenant(),
            # Taken off and attached again: still the same lecture.
            dedupe_key=f"recording:{lecture.id}:{user_id}",
        )
    return len(readers)
