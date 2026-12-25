"""Requests to hear when a group of a course opens (#371). Internal to the cohorts module.

A visitor of a course without an open group leaves their account, not an email
address: the address is already confirmed, and nobody can sign up somebody else.
A periodic task looks for courses that opened, so it doesn't matter which change
opened them (a new group, more seats, or publishing the course).
"""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.errors import NotFoundError
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.cohorts.models import CourseAlert
from edurima.modules.cohorts.service import CohortInfo, list_listed_cohorts

# People told in one run; the rest are told by the next one.
BATCH = 200
MAX_GROUPS = 500


async def is_on(session: AsyncSession, course_id: UUID, user_id: UUID) -> bool:
    """Whether the user asked to hear about this course."""
    row = await session.scalar(
        select(CourseAlert.id).where(
            CourseAlert.tenant_id == current_tenant(),
            CourseAlert.course_id == course_id,
            CourseAlert.user_id == user_id,
        )
    )
    return row is not None


async def turn_on(session: AsyncSession, course_id: UUID, user_id: UUID) -> None:
    """Ask for one email when a group opens; asking twice changes nothing.

    Raises:
        NotFoundError: No such published course, or a recorded one: it has no groups.
    """
    course = (await get_courses(session, {course_id})).get(course_id)
    if course is None or course.status != "published" or course.kind == "recorded":
        raise NotFoundError("Course not found.")
    await session.execute(
        insert(CourseAlert)
        .values(tenant_id=current_tenant(), course_id=course_id, user_id=user_id)
        .on_conflict_do_nothing()
    )


async def turn_off(session: AsyncSession, course_id: UUID, user_id: UUID) -> None:
    """Forget the request."""
    await session.execute(
        delete(CourseAlert).where(
            CourseAlert.tenant_id == current_tenant(),
            CourseAlert.course_id == course_id,
            CourseAlert.user_id == user_id,
        )
    )


def _link(locale: str, course: CourseInfo, group: CohortInfo) -> str:
    """The page to book from; the NextGen one also shows the curriculum."""
    page = (
        f"nextgen/courses/{course.slug}"
        if course.audience == "young"
        else f"courses/live/{group.slug}"
    )
    return f"{get_settings().web_base_url}/{locale}/{page}"


async def send_due(session: AsyncSession) -> int:
    """Email everyone whose course has a group open for booking, then forget them.

    Returns how many people were told.
    """
    waiting = set(
        await session.scalars(
            select(CourseAlert.course_id)
            .where(CourseAlert.tenant_id == current_tenant())
            .distinct()
        )
    )
    if not waiting:
        return 0
    courses = {
        course_id: course
        for course_id, course in (await get_courses(session, waiting)).items()
        if course.status == "published"
    }
    # The first group to start of each course that can be booked now.
    groups: dict[UUID, CohortInfo] = {}
    for group in await list_listed_cohorts(
        session, limit=MAX_GROUPS, after_id=None, course_ids=set(courses)
    ):
        first = groups.get(group.course_id)
        if group.bookable and (first is None or group.starts_on < first.starts_on):
            groups[group.course_id] = group
    if not groups:
        return 0

    alerts = list(
        await session.scalars(
            select(CourseAlert)
            .where(CourseAlert.tenant_id == current_tenant(), CourseAlert.course_id.in_(groups))
            .order_by(CourseAlert.id)
            .limit(BATCH)
        )
    )
    contacts = await get_user_contacts(session, {a.user_id for a in alerts})
    for alert in alerts:
        contact = contacts.get(alert.user_id)
        if contact is not None:
            course, group = courses[alert.course_id], groups[alert.course_id]
            arabic = contact.locale == "ar"
            await enqueue_job(
                session,
                "notifications.send_group_open",
                {
                    "email": contact.email,
                    "name": contact.full_name,
                    "locale": contact.locale,
                    "course_title": course.title_ar if arabic else course.title_en,
                    "cohort_name": group.name_ar if arabic else group.name_en,
                    "cohort_starts_on": group.starts_on.isoformat(),
                    "link": _link(contact.locale, course, group),
                },
                tenant_id=current_tenant(),
                # One email per request.
                dedupe_key=f"group-open:{alert.id}",
            )
        # The email is a one-time promise; asking again makes a new row.
        await session.delete(alert)
    await session.flush()
    return len(alerts)
