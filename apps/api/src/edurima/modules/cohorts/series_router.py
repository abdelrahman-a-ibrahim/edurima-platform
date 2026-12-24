"""Series of courses: the public catalog (#325) and the student's own series (#328).

It lives here and not in ``catalog`` because a series page shows the open groups
of its live courses. Prices are for display; checkout computes them again.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession
from edurima.core.errors import NotFoundError
from edurima.modules.auth.deps import CurrentUser
from edurima.modules.catalog import series
from edurima.modules.cohorts import service
from edurima.modules.cohorts.router import cohort_summary
from edurima.modules.cohorts.schemas import (
    Money,
    MySeriesCourseOut,
    MySeriesOut,
    SeriesCourseOut,
    SeriesDetailOut,
    SeriesOut,
)
from edurima.modules.learning.lessons import lesson_counts
from edurima.modules.learning.progress import course_view
from edurima.modules.learning.service import list_own_cohorts, list_own_courses

router = APIRouter(prefix="/catalog/series", tags=["catalog"])
my_router = APIRouter(tags=["live"])

# Far more groups than the courses on sale have at one time.
MAX_GROUPS = 500


async def _pages(session: AsyncSession, rows: list[series.SeriesInfo]) -> list[SeriesDetailOut]:
    """Add groups, prices and availability to series (two queries for all of them)."""
    ids = {m.course.id for info in rows for m in info.members}
    if not ids:
        return []
    lessons = await lesson_counts(session, ids)
    groups: dict[UUID, list[service.CohortInfo]] = {}
    for cohort in await service.list_listed_cohorts(
        session, limit=MAX_GROUPS, after_id=None, course_ids=ids
    ):
        groups.setdefault(cohort.course_id, []).append(cohort)

    pages = []
    for info in rows:
        courses = [
            _course(m, groups.get(m.course.id, []), m.course.id in lessons) for m in info.members
        ]
        pages.append(
            SeriesDetailOut(
                id=info.id,
                slug=info.slug,
                title_en=info.title_en,
                title_ar=info.title_ar,
                summary_en=info.summary_en,
                summary_ar=info.summary_ar,
                description_en=info.description_en,
                description_ar=info.description_ar,
                course_count=len(courses),
                price=Money(egp_minor=info.price_egp_minor, usd_minor=info.price_usd_minor),
                separate_price=Money(
                    egp_minor=sum(c.price.egp_minor for c in courses),
                    usd_minor=sum(c.price.usd_minor for c in courses),
                ),
                available=all(c.available for c in courses),
                courses=courses,
            )
        )
    return pages


def _course(
    member: series.SeriesMember, cohorts: list[service.CohortInfo], has_lessons: bool
) -> SeriesCourseOut:
    """One course of the page, with its groups in starting order."""
    course = member.course
    groups = [cohort_summary(c, course, None) for c in sorted(cohorts, key=lambda c: c.starts_on)]
    # A group can have its own price, so "bought alone" is the cheapest open group.
    open_ids = {c.id for c in cohorts if c.bookable}
    prices = [g.price for g in groups if g.id in open_ids]
    recorded = course.kind == "recorded"
    return SeriesCourseOut(
        id=course.id,
        slug=course.slug,
        kind=course.kind,
        title_en=course.title_en,
        title_ar=course.title_ar,
        summary_en=course.summary_en,
        summary_ar=course.summary_ar,
        level_en=member.level_en,
        level_ar=member.level_ar,
        price=Money(
            egp_minor=min((p.egp_minor for p in prices), default=course.price_egp_minor),
            usd_minor=min((p.usd_minor for p in prices), default=course.price_usd_minor),
        ),
        available=has_lessons if recorded else bool(open_ids),
        groups=[] if recorded else groups,
    )


@router.get("")
async def list_series(session: ReadSession) -> list[SeriesOut]:
    """Series on sale, newest first."""
    pages = await _pages(session, await series.list_on_sale(session))
    return [SeriesOut(**page.model_dump(include=set(SeriesOut.model_fields))) for page in pages]


@router.get("/{slug}")
async def get_series(slug: str, session: ReadSession) -> SeriesDetailOut:
    """One series with its courses and their open groups."""
    rows = [info for info in await series.list_on_sale(session) if info.slug == slug]
    if not rows:
        raise NotFoundError("Series not found.")
    return (await _pages(session, rows))[0]


# --- My learning (#328) -----------------------------------------------------------------------
async def _attended(session: AsyncSession, cohort_id: UUID) -> int:
    """Share of the group's lectures that are over, in percent."""
    lectures = [
        x for x in await service.get_schedule(session, cohort_id) if x.status != "cancelled"
    ]
    now = datetime.now(UTC)
    over = sum(
        x.status == "ended" or x.starts_at + timedelta(minutes=x.duration_minutes) <= now
        for x in lectures
    )
    return over * 100 // len(lectures) if lectures else 0


async def _my_course(
    session: AsyncSession,
    member: series.SeriesMember,
    user_id: UUID,
    *,
    recorded: bool,
    cohort_ids: list[UUID],
) -> MySeriesCourseOut:
    """One course of the student's series: their progress, or how to get it."""
    course = member.course
    percent, on_sale, group_slug = 0, False, None
    if recorded:
        percent = (await course_view(session, course, user_id)).percent
    elif cohort_ids:
        # In two groups of one course: the one that got further.
        percent = max([await _attended(session, i) for i in cohort_ids])
    elif course.kind == "recorded":
        on_sale = course.id in await lesson_counts(session, {course.id})
    else:
        cohorts = await service.list_listed_cohorts(
            session, limit=MAX_GROUPS, after_id=None, course_ids={course.id}
        )
        first = min((c for c in cohorts if c.bookable), key=lambda c: c.starts_on, default=None)
        on_sale, group_slug = first is not None, first.slug if first else None
    return MySeriesCourseOut(
        id=course.id,
        slug=course.slug,
        kind=course.kind,
        title_en=course.title_en,
        title_ar=course.title_ar,
        level_en=member.level_en,
        level_ar=member.level_ar,
        owned=recorded or bool(cohort_ids),
        percent=percent,
        cohort_ids=cohort_ids,
        on_sale=on_sale,
        group_slug=group_slug,
    )


@my_router.get("/me/series")
async def my_series(user: CurrentUser, session: ReadSession) -> list[MySeriesOut]:
    """Series the student has a course of, with progress and what is missing.

    An archived series still groups the student's courses. Courses that are not
    published are listed only if the student has them. Courses of a school's class
    aren't theirs, so they don't count here (#383).
    """
    recorded = set(await list_own_courses(session, user.user_id))
    cohorts: dict[UUID, list[UUID]] = {}
    mine = await service.courses_of(session, set(await list_own_cohorts(session, user.user_id)))
    for cohort_id, course_id in sorted(mine.items()):
        cohorts.setdefault(course_id, []).append(cohort_id)
    owned = recorded | cohorts.keys()

    out = []
    for info in await series.list_series(session) if owned else []:
        if info.status == "draft" or not any(m.course.id in owned for m in info.members):
            continue
        # A student has a handful of courses, so a few small queries each are fine.
        courses = [
            await _my_course(
                session,
                m,
                user.user_id,
                recorded=m.course.id in recorded,
                cohort_ids=cohorts.get(m.course.id, []),
            )
            for m in info.members
            if m.course.id in owned or m.course.status == "published"
        ]
        out.append(
            MySeriesOut(
                id=info.id,
                slug=info.slug,
                title_en=info.title_en,
                title_ar=info.title_ar,
                on_sale=info.on_sale,
                percent=sum(c.percent for c in courses) // len(courses),
                next_course_id=next((c.id for c in courses if c.owned and c.percent < 100), None),
                courses=courses,
            )
        )
    return out
