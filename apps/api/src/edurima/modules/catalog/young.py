"""Courses for ages 9 to 17, Edurima NextGen: their profile and curriculum (#370).

Other modules use ``list_young``, ``get_young`` and ``YoungCourse``; the rest is
for the admin endpoints. A course is young exactly while it has a profile, so
the two can never disagree.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.admin import get_course_row
from edurima.modules.catalog.models import Course, CourseUnit, SeriesCourse, YoungProfile
from edurima.modules.catalog.service import CourseInfo, get_courses

PROFILE_FIELDS = (
    "subject",
    "age_min",
    "age_max",
    "secondary",
    "position",
    "needs_en",
    "needs_ar",
    "project_en",
    "project_ar",
)
UNIT_FIELDS = ("title_en", "title_ar", "body_en", "body_ar")


@dataclass(frozen=True)
class Unit:
    """One unit of the curriculum."""

    title_en: str
    title_ar: str
    body_en: str
    body_ar: str


@dataclass(frozen=True)
class YoungCourse:
    """A course with what parents and students ask about it."""

    course: CourseInfo
    subject: str
    age_min: int
    age_max: int
    secondary: bool
    position: int
    needs_en: str
    needs_ar: str
    project_en: str
    project_ar: str
    units: tuple[Unit, ...]


async def _load(session: AsyncSession, *where: Any) -> list[YoungCourse]:
    """Young courses that match, in list order (three queries for all of them)."""
    profiles = list(
        await session.scalars(
            select(YoungProfile)
            .join(Course, Course.id == YoungProfile.course_id)
            .where(YoungProfile.tenant_id == current_tenant(), *where)
            .order_by(YoungProfile.position, YoungProfile.age_min, YoungProfile.id)
        )
    )
    ids = {p.course_id for p in profiles}
    if not ids:
        return []
    courses = await get_courses(session, ids)
    units: dict[UUID, list[Unit]] = {}
    for unit in await session.scalars(
        select(CourseUnit)
        .where(CourseUnit.tenant_id == current_tenant(), CourseUnit.course_id.in_(ids))
        .order_by(CourseUnit.course_id, CourseUnit.position)
    ):
        units.setdefault(unit.course_id, []).append(
            Unit(**{field: getattr(unit, field) for field in UNIT_FIELDS})
        )
    return [
        YoungCourse(
            course=courses[p.course_id],
            units=tuple(units.get(p.course_id, [])),
            **{field: getattr(p, field) for field in PROFILE_FIELDS},
        )
        for p in profiles
    ]


async def list_young(session: AsyncSession) -> list[YoungCourse]:
    """The published ones, in the order the admin chose."""
    return await _load(session, Course.status == "published")


async def get_young(session: AsyncSession, course_id: UUID) -> YoungCourse | None:
    """One course's profile, whatever its status; None for an adults' course."""
    found = await _load(session, Course.id == course_id)
    return found[0] if found else None


# --- Admin ---------------------------------------------------------------------------------
async def save_profile(
    session: AsyncSession, course_id: UUID, fields: dict[str, Any], *, cohort_count: int
) -> None:
    """Make a course a young one, or change its profile.

    Raises:
        ConflictError: Adults may already be in its groups, or it is in a series
            (series are sold to adults, as a whole).
    """
    course = await get_course_row(session, course_id)
    row = await session.scalar(select(YoungProfile).where(YoungProfile.course_id == course.id))
    if row is None:
        if cohort_count > 0:
            raise ConflictError("This course already has groups.", reason="has_cohorts")
        if await session.scalar(select(exists().where(SeriesCourse.course_id == course.id))):
            raise ConflictError("This course is in a series.", reason="course_in_series")
        # On sale to adults right now: hide it until its curriculum is ready.
        if course.status == "published":
            course.status = "draft"
        course.audience = "young"
        row = YoungProfile(tenant_id=current_tenant(), course_id=course.id)
        session.add(row)
    for name, value in fields.items():
        setattr(row, name, value)
    await session.flush()


async def drop_profile(session: AsyncSession, course_id: UUID, *, cohort_count: int) -> None:
    """Make it an adults' course again, as a draft; its curriculum stays.

    Raises:
        ConflictError: Young students may already be in its groups.
    """
    course = await get_course_row(session, course_id)
    if course.audience == "adult":
        return
    if cohort_count > 0:
        raise ConflictError("This course already has groups.", reason="has_cohorts")
    await session.execute(delete(YoungProfile).where(YoungProfile.course_id == course.id))
    course.audience = "adult"
    course.status = "draft"
    await session.flush()


async def list_units(session: AsyncSession, course_id: UUID) -> list[Unit]:
    """A course's curriculum, for the admin panel."""
    course = await get_course_row(session, course_id)
    rows = await session.scalars(
        select(CourseUnit).where(CourseUnit.course_id == course.id).order_by(CourseUnit.position)
    )
    return [Unit(**{field: getattr(u, field) for field in UNIT_FIELDS}) for u in rows]


async def save_units(session: AsyncSession, course_id: UUID, units: list[dict[str, str]]) -> None:
    """Replace the whole curriculum, in the given order.

    Raises:
        ConflictError: It would leave a published young course without one.
    """
    course = await get_course_row(session, course_id)
    if not units and course.audience == "young" and course.status == "published":
        raise ConflictError("Add the curriculum first.", reason="missing_units")
    # Nothing points at these rows, so writing them again is the simplest way.
    await session.execute(delete(CourseUnit).where(CourseUnit.course_id == course.id))
    session.add_all(
        CourseUnit(tenant_id=current_tenant(), course_id=course.id, position=position, **unit)
        for position, unit in enumerate(units, start=1)
    )
    await session.flush()
