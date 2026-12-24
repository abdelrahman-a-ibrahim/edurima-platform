"""The weekly email to guardians (#378).

1. ``queue_due`` (periodic) runs from Saturday 10:00 in Cairo, when a week has
   just ended. It marks each guardian as done for the week and queues one job.
2. ``email_guardian`` (that job) collects last week of each child and queues the
   email. A child with nothing to report is left out; without any, no email.

The mark and the job are saved together, so a restart sends nothing twice.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.ids import new_id
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.auth.service import get_user_contact
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.attendance import lectures_of
from edurima.modules.cohorts.service import get_cohort
from edurima.modules.exercises.service import list_for_student
from edurima.modules.learning.progress import my_courses
from edurima.modules.points.service import week_start
from edurima.modules.reports.models import WeeklyEmail
from edurima.modules.reports.service import points_of

EMAIL_JOB = "reports.weekly_email"
# People read it in the morning; a worker that was down can still catch up until Monday.
SEND_FROM, SEND_UNTIL = timedelta(hours=10), timedelta(days=2)
BATCH = 200


# --- The guardian's choice -----------------------------------------------------------------
async def is_wanted(session: AsyncSession, user_id: UUID) -> bool:
    """Whether this guardian gets the email (yes, unless they switched it off)."""
    choice = await session.scalar(
        select(WeeklyEmail.wanted).where(
            WeeklyEmail.tenant_id == current_tenant(), WeeklyEmail.user_id == user_id
        )
    )
    return choice is not False


async def _save(session: AsyncSession, user_id: UUID, **values: Any) -> None:
    """Change the guardian's row, or make it."""
    await session.execute(
        insert(WeeklyEmail)
        .values(id=new_id(), tenant_id=current_tenant(), user_id=user_id, **values)
        .on_conflict_do_update(
            index_elements=["user_id"], set_={**values, "updated_at": func.now()}
        )
    )


async def set_wanted(session: AsyncSession, user_id: UUID, wanted: bool) -> None:
    """Switch the email on or off."""
    await _save(session, user_id, wanted=wanted)


# --- Sending ---------------------------------------------------------------------------------
async def queue_due(session: AsyncSession, now: datetime | None = None) -> int:
    """Queue this week's emails, some guardians at a time; returns how many."""
    now = now or datetime.now(UTC)
    start = week_start(now)
    if not start + SEND_FROM <= now < start + SEND_UNTIL:
        return 0
    week = start.date()
    handled = select(WeeklyEmail.user_id).where(
        WeeklyEmail.tenant_id == current_tenant(),
        (WeeklyEmail.last_week >= week) | WeeklyEmail.wanted.is_(False),
    )
    guardians = managed.guardian_ids().subquery()
    due = list(
        await session.scalars(
            select(guardians.c.guardian_id)
            .where(guardians.c.guardian_id.not_in(handled))
            .order_by(guardians.c.guardian_id)
            .limit(BATCH)
        )
    )
    for guardian_id in due:
        await _save(session, guardian_id, last_week=week)
        await enqueue_job(
            session,
            EMAIL_JOB,
            {"guardian_id": str(guardian_id), "week": week.isoformat()},
            tenant_id=current_tenant(),
            dedupe_key=f"weekly-report:{guardian_id}:{week}",
        )
    return len(due)


async def _child_week(
    session: AsyncSession, settings: Settings, child: managed.Account, week: date
) -> dict[str, Any] | None:
    """The seven days before ``week`` for one child; None when there is nothing to say."""
    # ``week`` is the Saturday the email belongs to. Counting from it, not from
    # today, gives the same report when the job runs late.
    until = week_start(datetime(week.year, week.month, week.day, 12, tzinfo=UTC))
    since = week_start(until, back=1)
    lectures = await lectures_of(session, settings, child.id)
    past = [x for x in lectures if since <= x.starts_at < until]
    held = [x for x in past if x.state in ("attended", "missed")]
    lessons = sum(
        lesson.completed_at is not None and since <= lesson.completed_at < until
        for course in await my_courses(session, child.id)
        for lesson in course.lessons
    )
    exercises = sum(
        any(since <= attempt.created_at < until for attempt in view.progress.attempts)
        for view in await list_for_student(session, child.id)
    )
    # 1, unless the job waited for more than a week.
    weeks_back = round((week_start() - since) / timedelta(days=7))
    points = await points_of(session, child.id, weeks_back=weeks_back)
    # Lectures are in order of time.
    coming = next((x for x in lectures if x.state in ("open", "coming")), None)
    if not (held or lessons or exercises or coming):
        return None

    following = None
    if coming is not None:
        cohort = await get_cohort(session, coming.cohort_id)
        course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
        following = {
            "course_title": {"en": course.title_en, "ar": course.title_ar},
            "title": {"en": coming.title_en, "ar": coming.title_ar},
            "starts_at": coming.starts_at.isoformat(),
            "timezone": cohort.timezone,
        }
    return {
        "name": child.full_name,
        "attended": sum(x.state == "attended" for x in held),
        "held": len(held),
        "lessons": lessons,
        "exercises": exercises,
        "points": points.this_week if points else None,
        "next": following,
    }


async def email_guardian(
    session: AsyncSession, settings: Settings, guardian_id: UUID, week: date
) -> bool:
    """Queue one guardian's email; returns whether there was something to send."""
    guardian = await get_user_contact(session, guardian_id)
    # They may have switched it off or deleted the account since it was queued.
    if guardian is None or not await is_wanted(session, guardian_id):
        return False
    children = [
        await _child_week(session, settings, child, week)
        for child in await managed.list_children(session, guardian_id)
        # A stopped account has no lessons to report.
        if child.is_active and not child.awaiting_consent
    ]
    report = [child for child in children if child is not None]
    if not report:
        return False
    link = f"{settings.web_base_url}/{guardian.locale}/family"
    await enqueue_job(
        session,
        "notifications.send_weekly_report",
        {
            "email": guardian.email,
            "locale": guardian.locale,
            "name": guardian.full_name,
            "children": report,
            "link": link,
            "settings_link": f"{link}#weekly-email",
        },
        tenant_id=current_tenant(),
        dedupe_key=f"weekly-report-email:{guardian_id}:{week}",
    )
    return True
