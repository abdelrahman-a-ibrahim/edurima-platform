"""Public interface of the catalog module (other modules may import this file only).

Returns plain dataclasses, never ORM objects, so callers can't depend on the
catalog's tables or lazily load its relationships.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.models import Course


@dataclass(frozen=True)
class CourseInfo:
    """What other modules need to know about a course."""

    id: UUID
    slug: str
    kind: str
    status: str
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str
    description_en: str
    description_ar: str
    teaching_language: str
    price_egp_minor: int
    price_usd_minor: int
    # Its videos play only in our apps (#170).
    app_only: bool
    # "young" courses are sold only in Edurima NextGen (#370).
    audience: str


def _info(course: Course) -> CourseInfo:
    return CourseInfo(
        id=course.id,
        slug=course.slug,
        kind=course.kind,
        status=course.status,
        title_en=course.title_en,
        title_ar=course.title_ar,
        summary_en=course.summary_en,
        summary_ar=course.summary_ar,
        description_en=course.description_en,
        description_ar=course.description_ar,
        teaching_language=course.teaching_language,
        price_egp_minor=course.price_egp_minor,
        price_usd_minor=course.price_usd_minor,
        app_only=course.app_only,
        audience=course.audience,
    )


async def published_course_ids(session: AsyncSession, kind: str) -> set[UUID]:
    """Ids of the current tenant's published courses of one kind for adults (catalog filter)."""
    rows = await session.scalars(
        select(Course.id).where(
            Course.tenant_id == current_tenant(),
            Course.kind == kind,
            Course.audience == "adult",
            Course.status == "published",
        )
    )
    return set(rows)


async def list_published(session: AsyncSession, kind: str) -> list[CourseInfo]:
    """Published courses of one kind for adults, newest first."""
    rows = await session.scalars(
        select(Course)
        .where(
            Course.tenant_id == current_tenant(),
            Course.kind == kind,
            Course.audience == "adult",
            Course.status == "published",
        )
        .order_by(Course.id.desc())
    )
    return [_info(c) for c in rows]


async def get_published_course(session: AsyncSession, slug: str) -> CourseInfo:
    """The course at this public address.

    Raises:
        NotFoundError: Unknown, or not published.
    """
    row = await session.scalar(
        select(Course).where(
            Course.tenant_id == current_tenant(), Course.slug == slug, Course.status == "published"
        )
    )
    if row is None:
        raise NotFoundError("Course not found.")
    return _info(row)


async def get_courses(session: AsyncSession, ids: set[UUID]) -> dict[UUID, CourseInfo]:
    """Return the current tenant's courses with these ids, keyed by id (one query)."""
    if not ids:
        return {}
    rows = await session.scalars(
        select(Course).where(Course.tenant_id == current_tenant(), Course.id.in_(ids))
    )
    return {c.id: _info(c) for c in rows}
