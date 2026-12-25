"""Emails about schedule changes (#423). Internal to the cohorts module.

An admin moves, cancels or adds a lecture; the students and instructors of the
group get one email that lists what changed. Each lecture remembers the start
time people were told (``announced_starts_at``), so a lecture that is moved and
moved back sends nothing, and fixing a title never sends anything.

``changed_at`` is set while a lecture has a change nobody was told about yet.
The periodic task waits until the group's changes settle, so ten edits in a row
become one email.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts import admin
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.learning.service import list_cohort_enrollments

# How long a group's schedule must stay untouched before the email leaves.
QUIET = timedelta(minutes=10)
# A lecture that starts soon can't wait that long.
SOON = timedelta(hours=3)
QUIET_SOON = timedelta(minutes=2)
# Groups people study in. A draft has nobody to tell; a closed group has no next lecture.
ACTIVE_STATUSES = ("open", "full", "running", "private")


def kind_of(lecture: CohortSession, now: datetime) -> str | None:
    """What to tell people about a changed lecture: moved, cancelled, added or nothing."""
    told, changed = lecture.announced_starts_at, lecture.changed_at or now
    if lecture.status == "cancelled":
        # Cancelling a lecture whose time had already passed is housekeeping.
        return "cancelled" if told is not None and told > changed else None
    if lecture.status != "scheduled" or lecture.starts_at <= now:
        return None
    if told is None:
        return "added"
    return "moved" if told != lecture.starts_at else None


def _settled(lectures: list[CohortSession], now: datetime) -> bool:
    """Whether the admin seems done changing this group's schedule."""
    newest = max(x.changed_at for x in lectures if x.changed_at)
    times = [t for x in lectures for t in (x.starts_at, x.announced_starts_at) if t]
    urgent = any(now - QUIET <= t <= now + SOON for t in times)
    return now - newest >= (QUIET_SOON if urgent else QUIET)


async def announce(session: AsyncSession, now: datetime | None = None) -> int:
    """Email the settled changes of every group; return how many emails were enqueued."""
    now = now or datetime.now(UTC)
    # Rows an admin is editing right now are skipped; the next run sees the result.
    rows = await session.scalars(
        select(CohortSession)
        .join(Cohort, Cohort.id == CohortSession.cohort_id)
        .where(
            CohortSession.tenant_id == current_tenant(),
            CohortSession.changed_at.is_not(None),
            Cohort.status.in_(ACTIVE_STATUSES),
        )
        .order_by(CohortSession.cohort_id, CohortSession.position)
        .with_for_update(of=CohortSession, skip_locked=True)
        .execution_options(populate_existing=True)
    )
    groups: dict[UUID, list[CohortSession]] = {}
    for lecture in rows:
        groups.setdefault(lecture.cohort_id, []).append(lecture)

    sent = 0
    for cohort_id, lectures in groups.items():
        if not _settled(lectures, now):
            continue
        told = [(x, kind) for x in lectures if (kind := kind_of(x, now))]
        if told:
            sent += await _email_group(session, cohort_id, told)
        # From here on, this is the schedule people know.
        for lecture in lectures:
            cancelled = lecture.status == "cancelled"
            lecture.announced_starts_at = None if cancelled else lecture.starts_at
            lecture.changed_at = None
    await session.flush()
    return sent


async def _email_group(
    session: AsyncSession, cohort_id: UUID, told: list[tuple[CohortSession, str]]
) -> int:
    """Enqueue one email per student and instructor of a group."""
    cohort = await admin.get_cohort_row(session, cohort_id)
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    # Whoever joined after a change saw the new time when they joined. Instructors
    # always hear about it.
    joined: dict[UUID, datetime | None] = {
        e.user_id: e.enrolled_at
        for e in await list_cohort_enrollments(session, cohort_id)
        if e.status == "active"
    }
    joined.update(dict.fromkeys(await admin.list_instructor_ids(session, cohort_id)))
    contacts = await get_user_contacts(session, set(joined))
    newest = max(x.changed_at for x, _ in told if x.changed_at)

    sent = 0
    for user_id, since in joined.items():
        contact = contacts.get(user_id)
        news = [
            _item(x, kind)
            for x, kind in told
            if since is None or (x.changed_at and since < x.changed_at)
        ]
        # A deleted account has no address.
        if contact is None or not contact.email or not news:
            continue
        arabic = contact.locale == "ar"
        await enqueue_job(
            session,
            "notifications.send_schedule_change",
            {
                "user_id": str(user_id),
                "email": contact.email,
                "name": contact.full_name,
                "locale": contact.locale,
                "course_title": course.title_ar if arabic else course.title_en,
                "cohort_name": cohort.name_ar if arabic else cohort.name_en,
                "timezone": cohort.timezone,
                "changes": news,
                "link": f"{get_settings().web_base_url}/{contact.locale}/dashboard",
            },
            tenant_id=current_tenant(),
            dedupe_key=f"schedule:{cohort_id}:{user_id}:{newest.isoformat()}",
        )
        sent += 1
    return sent


def _item(lecture: CohortSession, kind: str) -> dict[str, Any]:
    """One changed lecture, as the email needs it."""
    before = lecture.announced_starts_at
    return {
        "kind": kind,
        "title_en": lecture.title_en,
        "title_ar": lecture.title_ar,
        "before": before.isoformat() if before else None,
        "after": None if kind == "cancelled" else lecture.starts_at.isoformat(),
    }
