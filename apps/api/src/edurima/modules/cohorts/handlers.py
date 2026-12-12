"""Cohort background work: session reminders 24 hours and 1 hour before (#132).

Runs every 5 minutes (one worker at a time). For each upcoming session and each
enrolled student it enqueues one email job with a dedupe key, so every student
gets each reminder exactly once no matter how often this runs. Students who
enroll late still get an "upcoming session" reminder.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.jobs import enqueue_job
from edurima.core.queue.registry import periodic_task
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.learning.service import list_cohort_members

# (kind, how long before the start it becomes due)
REMINDERS = (("24h", timedelta(hours=24)), ("1h", timedelta(hours=1)))


@periodic_task("cohorts.session_reminders", every_seconds=300)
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

    considered = 0
    for s, cohort in rows:
        until_start = s.starts_at - now
        # The most specific reminder that is due (1h beats 24h).
        kind = next(k for k, lead in reversed(REMINDERS) if until_start <= lead)
        local_time = s.starts_at.astimezone(ZoneInfo(cohort.timezone))
        for user_id in await list_cohort_members(session, cohort.id):
            contact = await get_user_contact(session, user_id)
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
                    "cohort_name": cohort.name_ar if contact.locale == "ar" else cohort.name_en,
                    "starts_local": local_time.strftime("%Y-%m-%d %H:%M"),
                    "timezone": cohort.timezone,
                    "link": f"{settings.web_base_url}/{contact.locale}/dashboard",
                },
                tenant_id=current_tenant(),
                # One reminder of each kind per student per session, ever.
                dedupe_key=f"reminder:{kind}:{s.id}:{user_id}",
            )
    return considered
