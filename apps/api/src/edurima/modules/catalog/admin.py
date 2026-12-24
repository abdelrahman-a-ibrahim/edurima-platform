"""Admin management of courses (#213).

Courses start as drafts. Publishing needs titles and summaries in both
languages; archiving hides a course from new cohorts. A course with cohorts
can't change its kind (live/workshop/recorded) or be deleted (archive it instead),
because cohorts and orders point at it.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.models import Course, CourseUnit


async def get_course_row(session: AsyncSession, course_id: UUID) -> Course:
    """Load a course of the current tenant for editing."""
    course = await session.scalar(
        select(Course).where(Course.tenant_id == current_tenant(), Course.id == course_id)
    )
    if course is None:
        raise NotFoundError("Course not found.")
    return course


async def _ensure_slug_free(session: AsyncSession, slug: str, except_id: UUID | None) -> None:
    """Course addresses are unique per tenant."""
    other = await session.scalar(
        select(Course.id).where(Course.tenant_id == current_tenant(), Course.slug == slug)
    )
    if other is not None and other != except_id:
        raise ConflictError("Another course already uses this address.", reason="slug_taken")


def _ready_to_publish(course: Course) -> None:
    """A published course needs titles and summaries in both languages."""
    if not (course.summary_en.strip() and course.summary_ar.strip()):
        raise ConflictError("Add a summary in both languages first.", reason="missing_summary")


async def _ready_for_the_young(session: AsyncSession, course: Course) -> None:
    """Parents decide by the curriculum, so a young course is never published without one."""
    if course.audience == "young" and not await session.scalar(
        select(exists().where(CourseUnit.course_id == course.id))
    ):
        raise ConflictError("Add the curriculum first.", reason="missing_units")


async def create_course(session: AsyncSession, fields: dict[str, Any]) -> Course:
    """Create a course (draft unless asked otherwise and ready)."""
    await _ensure_slug_free(session, fields["slug"], None)
    course = Course(tenant_id=current_tenant(), **fields)
    if course.status == "published":
        _ready_to_publish(course)
    session.add(course)
    await session.flush()
    return course


async def update_course(
    session: AsyncSession, course_id: UUID, changes: dict[str, Any], *, cohort_count: int
) -> Course:
    """Apply admin edits; ``cohort_count`` is how many cohorts use the course."""
    course = await get_course_row(session, course_id)
    if "slug" in changes and changes["slug"] != course.slug:
        await _ensure_slug_free(session, changes["slug"], course.id)
    if "kind" in changes and changes["kind"] != course.kind and cohort_count > 0:
        raise ConflictError("This course already has cohorts.", reason="has_cohorts")
    for key, value in changes.items():
        setattr(course, key, value)
    if course.status == "published":
        _ready_to_publish(course)
        await _ready_for_the_young(session, course)
    await session.flush()
    return course


async def list_course_rows(session: AsyncSession) -> list[Course]:
    """All courses, by English title."""
    rows = await session.scalars(
        select(Course).where(Course.tenant_id == current_tenant()).order_by(Course.title_en)
    )
    return list(rows)
