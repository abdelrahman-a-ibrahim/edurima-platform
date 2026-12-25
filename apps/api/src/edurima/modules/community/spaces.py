"""Spaces, as admins manage them (#356, #361)."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.service import get_courses
from edurima.modules.community.models import CommunityPost, CommunitySpace

# A new academy starts with these; admins rename or close them.
DEFAULT_SPACES: tuple[dict[str, Any], ...] = (
    {
        "slug": "announcements",
        "title_en": "Announcements",
        "title_ar": "الإعلانات",
        "description_en": "News from the team.",
        "description_ar": "أخبار من فريقنا.",
        "staff_posts_only": True,
    },
    {
        "slug": "general",
        "title_en": "General",
        "title_ar": "نقاش عام",
        "description_en": "Introduce yourself and talk with other students.",
        "description_ar": "عرّفنا بنفسك وتحدّث مع بقية الطلاب.",
    },
    {
        "slug": "questions",
        "title_en": "Questions",
        "title_ar": "الأسئلة",
        "description_en": "Ask about anything technical, and help others.",
        "description_ar": "اسأل عن أي موضوع تقني، وساعد غيرك.",
    },
)


async def create_default_spaces(session: AsyncSession) -> int:
    """Give an academy without spaces the first ones; returns how many were made."""
    exists = await session.scalar(
        select(CommunitySpace.id).where(CommunitySpace.tenant_id == current_tenant()).limit(1)
    )
    if exists is not None:
        return 0
    session.add_all(
        CommunitySpace(tenant_id=current_tenant(), position=position, **values)
        for position, values in enumerate(DEFAULT_SPACES)
    )
    await session.flush()
    return len(DEFAULT_SPACES)


async def list_all(session: AsyncSession) -> list[tuple[CommunitySpace, int]]:
    """Every space with its number of visible posts, in order."""
    counts = (
        select(CommunityPost.space_id, func.count().label("n"))
        .where(CommunityPost.tenant_id == current_tenant(), CommunityPost.removed_at.is_(None))
        .group_by(CommunityPost.space_id)
        .subquery()
    )
    rows = await session.execute(
        select(CommunitySpace, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.space_id == CommunitySpace.id)
        .where(CommunitySpace.tenant_id == current_tenant())
        .order_by(CommunitySpace.position, CommunitySpace.id)
    )
    return [(space, count) for space, count in rows]


async def create(session: AsyncSession, values: dict[str, Any]) -> CommunitySpace:
    """Add a space.

    Raises:
        NotFoundError: The course doesn't exist.
        ConflictError: The slug is taken, the course has a space already, or it is
            for ages 9 to 17.
    """
    course_id = values.get("course_id")
    if course_id is not None:
        course = (await get_courses(session, {course_id})).get(course_id)
        if course is None:
            raise NotFoundError("Course not found.")
        # Its students have no community (#375).
        if course.audience == "young":
            raise ConflictError("This course is for ages 9 to 17.", reason="young_course")
    space = CommunitySpace(tenant_id=current_tenant(), **values)
    try:
        async with session.begin_nested():
            session.add(space)
    except IntegrityError as exc:
        reason = "course_has_space" if "course_id" in str(exc.orig) else "slug_taken"
        raise ConflictError("This space exists already.", reason=reason) from exc
    return space


async def get(session: AsyncSession, space_id: UUID) -> CommunitySpace:
    """One space of the current tenant.

    Raises:
        NotFoundError: Unknown id.
    """
    space = await session.scalar(
        select(CommunitySpace).where(
            CommunitySpace.tenant_id == current_tenant(), CommunitySpace.id == space_id
        )
    )
    if space is None:
        raise NotFoundError("Space not found.")
    return space
