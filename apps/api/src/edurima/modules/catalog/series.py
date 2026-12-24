"""Series: courses of one topic, sold one by one or together (#323).

The first half is what other modules read. Like ``service.py`` it returns plain
dataclasses. The second half holds the admin rules.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.models import Series, SeriesCourse
from edurima.modules.catalog.schemas import SeriesBadgeOut
from edurima.modules.catalog.service import CourseInfo, get_courses

# One course is not a series.
MIN_COURSES = 2


@dataclass(frozen=True)
class SeriesMember:
    """A course with its place in the series."""

    course: CourseInfo
    position: int
    level_en: str
    level_ar: str


@dataclass(frozen=True)
class SeriesInfo:
    """A series with its courses in order."""

    id: UUID
    slug: str
    status: str
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str
    description_en: str
    description_ar: str
    price_egp_minor: int
    price_usd_minor: int
    members: list[SeriesMember]

    @property
    def ready(self) -> bool:
        """Enough courses, and all of them published."""
        return len(self.members) >= MIN_COURSES and all(
            m.course.status == "published" for m in self.members
        )

    @property
    def on_sale(self) -> bool:
        """Whether students can see and buy it."""
        return self.status == "published" and self.ready


async def _load(session: AsyncSession, rows: list[Series]) -> list[SeriesInfo]:
    """Add the courses to series rows (two queries, whatever the number of series)."""
    links = list(
        await session.scalars(
            select(SeriesCourse)
            .where(
                SeriesCourse.tenant_id == current_tenant(),
                SeriesCourse.series_id.in_([row.id for row in rows]),
            )
            .order_by(SeriesCourse.position)
        )
    )
    courses = await get_courses(session, {link.course_id for link in links})
    return [
        SeriesInfo(
            id=row.id,
            slug=row.slug,
            status=row.status,
            title_en=row.title_en,
            title_ar=row.title_ar,
            summary_en=row.summary_en,
            summary_ar=row.summary_ar,
            description_en=row.description_en,
            description_ar=row.description_ar,
            price_egp_minor=row.price_egp_minor,
            price_usd_minor=row.price_usd_minor,
            members=[
                SeriesMember(courses[x.course_id], x.position, x.level_en, x.level_ar)
                for x in links
                if x.series_id == row.id
            ],
        )
        for row in rows
    ]


async def list_on_sale(session: AsyncSession) -> list[SeriesInfo]:
    """Series students can buy, newest first."""
    rows = await session.scalars(
        select(Series)
        .where(Series.tenant_id == current_tenant(), Series.status == "published")
        .order_by(Series.id.desc())
    )
    return [info for info in await _load(session, list(rows)) if info.on_sale]


async def badges(session: AsyncSession, course_ids: set[UUID]) -> dict[UUID, SeriesBadgeOut]:
    """The badge of each course that is in a series on sale, keyed by course id."""
    return {
        course_id: SeriesBadgeOut(
            slug=info.slug,
            title_en=info.title_en,
            title_ar=info.title_ar,
            level_en=member.level_en,
            level_ar=member.level_ar,
        )
        for course_id, (info, member) in (await series_of_courses(session, course_ids)).items()
    }


async def series_of_courses(
    session: AsyncSession, course_ids: set[UUID]
) -> dict[UUID, tuple[SeriesInfo, SeriesMember]]:
    """The series on sale each course belongs to, keyed by course id (for badges)."""
    rows = await session.scalars(
        select(Series).where(
            Series.tenant_id == current_tenant(),
            Series.status == "published",
            Series.id.in_(
                select(SeriesCourse.series_id).where(SeriesCourse.course_id.in_(course_ids))
            ),
        )
    )
    return {
        member.course.id: (info, member)
        for info in await _load(session, list(rows))
        if info.on_sale
        for member in info.members
        if member.course.id in course_ids
    }


# --- Admin ----------------------------------------------------------------------------------
@dataclass(frozen=True)
class CoursePlace:
    """A course to put in a series; the order of the list is the order of the series."""

    course_id: UUID
    level_en: str = ""
    level_ar: str = ""


async def list_series(session: AsyncSession) -> list[SeriesInfo]:
    """Every series, any status, newest first."""
    rows = await session.scalars(
        select(Series).where(Series.tenant_id == current_tenant()).order_by(Series.id.desc())
    )
    return await _load(session, list(rows))


async def _row(session: AsyncSession, series_id: UUID, *, lock: bool = False) -> Series:
    """One series row of the current tenant."""
    query = select(Series).where(Series.tenant_id == current_tenant(), Series.id == series_id)
    row = await session.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise NotFoundError("Series not found.")
    return row


async def get_series(session: AsyncSession, series_id: UUID) -> SeriesInfo:
    """One series, any status."""
    return (await _load(session, [await _row(session, series_id)]))[0]


async def _ensure_slug_free(session: AsyncSession, slug: str, except_id: UUID | None) -> None:
    """Series addresses are unique per tenant."""
    other = await session.scalar(
        select(Series.id).where(Series.tenant_id == current_tenant(), Series.slug == slug)
    )
    if other is not None and other != except_id:
        raise ConflictError("Another series already uses this address.", reason="slug_taken")


async def _checked(session: AsyncSession, row: Series) -> SeriesInfo:
    """The series after a change; a published one must still be fit for sale."""
    info = (await _load(session, [row]))[0]
    if info.status == "published":
        if not (info.summary_en.strip() and info.summary_ar.strip()):
            raise ConflictError("Add a summary in both languages first.", reason="missing_summary")
        if not info.ready:
            raise ConflictError(
                "A series needs at least two courses, all published.", reason="series_not_ready"
            )
    return info


async def create_series(session: AsyncSession, fields: dict[str, Any]) -> SeriesInfo:
    """Create a series; always a draft, because it has no courses yet."""
    await _ensure_slug_free(session, fields["slug"], None)
    row = Series(tenant_id=current_tenant(), **{**fields, "status": "draft"})
    session.add(row)
    await session.flush()
    return (await _load(session, [row]))[0]


async def update_series(
    session: AsyncSession, series_id: UUID, changes: dict[str, Any]
) -> SeriesInfo:
    """Edit, publish or archive a series."""
    row = await _row(session, series_id, lock=True)
    if "slug" in changes:
        await _ensure_slug_free(session, changes["slug"], row.id)
    for key, value in changes.items():
        setattr(row, key, value)
    await session.flush()
    return await _checked(session, row)


async def set_courses(
    session: AsyncSession, series_id: UUID, places: list[CoursePlace]
) -> SeriesInfo:
    """Replace the courses of a series: which ones, in which order, with which level names.

    Raises:
        BadRequestError: A course is unknown or named twice.
        ConflictError: A course is already in another series, or a published
            series would no longer be fit for sale.
    """
    row = await _row(session, series_id, lock=True)
    ids = {place.course_id for place in places}
    courses = await get_courses(session, ids)
    if len(ids) != len(places) or courses.keys() != ids:
        raise BadRequestError("Unknown or repeated course.", reason="unknown_course")
    # A series is sold to adults as a whole (#370).
    if any(course.audience == "young" for course in courses.values()):
        raise ConflictError("Courses for ages 9 to 17 can't be in a series.", reason="young_course")
    taken = await session.scalar(
        select(SeriesCourse.id)
        .where(SeriesCourse.course_id.in_(ids), SeriesCourse.series_id != series_id)
        .limit(1)
    )
    if taken is not None:
        raise ConflictError("A course is already in another series.", reason="course_in_series")
    # Nothing points at these rows, so writing them again is the simplest way.
    await session.execute(delete(SeriesCourse).where(SeriesCourse.series_id == series_id))
    session.add_all(
        SeriesCourse(
            tenant_id=current_tenant(),
            series_id=series_id,
            course_id=place.course_id,
            position=position,
            level_en=place.level_en,
            level_ar=place.level_ar,
        )
        for position, place in enumerate(places, start=1)
    )
    await session.flush()
    return await _checked(session, row)
