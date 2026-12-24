"""Series of courses in the public catalog (#325): no login needed.

It lives here and not in ``catalog`` because a series page shows the open groups
of its live courses. Prices are for display; checkout computes them again.
"""

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession
from edurima.core.errors import NotFoundError
from edurima.modules.catalog import series
from edurima.modules.cohorts import service
from edurima.modules.cohorts.router import cohort_summary
from edurima.modules.cohorts.schemas import (
    Money,
    SeriesCourseOut,
    SeriesDetailOut,
    SeriesOut,
)
from edurima.modules.learning.lessons import lesson_counts

router = APIRouter(prefix="/catalog/series", tags=["catalog"])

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
