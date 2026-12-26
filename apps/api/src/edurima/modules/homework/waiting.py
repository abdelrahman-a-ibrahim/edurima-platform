"""The instructor's daily email about work that waits for an answer (#456)."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import active_users, get_user_contacts
from edurima.modules.cohorts import service as cohorts
from edurima.modules.homework.models import Homework, HomeworkWork
from edurima.modules.learning.service import list_cohort_members

# In the morning, Cairo time: the platform's instructors work there.
ZONE = ZoneInfo("Africa/Cairo")
HOUR = 9


async def _waiting(session: AsyncSession) -> dict[UUID, int]:
    """How much work waits in each group, from students who are still in it."""
    rows = await session.execute(
        select(Homework.cohort_id, HomeworkWork.user_id, func.count())
        .join(HomeworkWork, HomeworkWork.homework_id == Homework.id)
        .where(Homework.tenant_id == current_tenant(), HomeworkWork.status == "handed_in")
        .group_by(Homework.cohort_id, HomeworkWork.user_id)
    )
    by_group: dict[UUID, dict[UUID, int]] = {}
    for cohort_id, user_id, count in rows:
        by_group.setdefault(cohort_id, {})[user_id] = count
    out = {}
    for cohort_id, counts in by_group.items():
        members = set(await list_cohort_members(session, cohort_id))
        if total := sum(n for user_id, n in counts.items() if user_id in members):
            out[cohort_id] = total
    return out


async def remind(session: AsyncSession, now: datetime | None = None) -> int:
    """Once a day after 9:00, one email per instructor with work to answer; return how many."""
    now = (now or datetime.now(ZONE)).astimezone(ZONE)
    if now.hour < HOUR:
        return 0
    # Which instructor waits for which groups: one email covers them all.
    waiting = await _waiting(session)
    groups: dict[UUID, list[UUID]] = {}
    for cohort_id in waiting:
        for user_id in await cohorts.instructors_of(session, cohort_id):
            groups.setdefault(user_id, []).append(cohort_id)
    people = await get_user_contacts(session, await active_users(session, set(groups)))
    for user_id, person in people.items():
        rows = [await cohorts.get_cohort(session, cohort_id) for cohort_id in groups[user_id]]
        await enqueue_job(
            session,
            "notifications.send_homework_waiting",
            {
                "email": person.email,
                "name": person.full_name,
                "locale": person.locale,
                "groups": [
                    {
                        "name": c.name_ar if person.locale == "ar" else c.name_en,
                        "count": waiting[c.id],
                    }
                    for c in sorted(rows, key=lambda c: c.starts_on)
                ],
                "link": f"{get_settings().web_base_url}/{person.locale}/teaching",
            },
            tenant_id=current_tenant(),
            # The task runs often; the day in the key makes it one email.
            dedupe_key=f"homework-waiting:{user_id}:{now.date().isoformat()}",
        )
    return len(people)
