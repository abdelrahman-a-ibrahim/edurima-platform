"""Recorded courses in the public catalog (#30): no login needed.

What the outline shows and hides is in ``outline.py``.
"""

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from edurima.core.db.deps import ReadSession
from edurima.core.errors import NotFoundError
from edurima.modules.catalog.schemas import SeriesBadgeOut
from edurima.modules.catalog.series import badges
from edurima.modules.catalog.service import CourseInfo, list_published
from edurima.modules.learning import lessons
from edurima.modules.learning.outline import OutlineLessonOut, list_outline

router = APIRouter(prefix="/catalog", tags=["catalog"])


class RecordedCourseOut(BaseModel):
    """A recorded course on sale."""

    id: UUID
    slug: str
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str
    teaching_language: str
    price_egp_minor: int
    price_usd_minor: int
    lesson_count: int
    # Null when the course is in no series on sale (#325).
    series: SeriesBadgeOut | None


class RecordedCourseDetailOut(RecordedCourseOut):
    """The course page."""

    description_en: str
    description_ar: str
    lessons: list[OutlineLessonOut]


def _summary(course: CourseInfo, count: int, series: SeriesBadgeOut | None) -> RecordedCourseOut:
    """The catalog card of a course."""
    return RecordedCourseOut(
        id=course.id,
        slug=course.slug,
        title_en=course.title_en,
        title_ar=course.title_ar,
        summary_en=course.summary_en,
        summary_ar=course.summary_ar,
        teaching_language=course.teaching_language,
        price_egp_minor=course.price_egp_minor,
        price_usd_minor=course.price_usd_minor,
        lesson_count=count,
        series=series,
    )


@router.get("/recorded-courses")
async def list_recorded_courses(session: ReadSession) -> list[RecordedCourseOut]:
    """Published recorded courses that have lessons, newest first."""
    courses = await list_published(session, "recorded")
    counts = await lessons.lesson_counts(session, {c.id for c in courses})
    in_series = await badges(session, set(counts))
    return [_summary(c, counts[c.id], in_series.get(c.id)) for c in courses if c.id in counts]


@router.get("/recorded-courses/{slug}")
async def get_recorded_course(slug: str, session: ReadSession) -> RecordedCourseDetailOut:
    """One course with its outline."""
    course = next((c for c in await list_published(session, "recorded") if c.slug == slug), None)
    outline = await list_outline(session, course) if course else []
    if course is None or not outline:
        raise NotFoundError("Course not found.")
    in_series = await badges(session, {course.id})
    return RecordedCourseDetailOut(
        **_summary(course, len(outline), in_series.get(course.id)).model_dump(),
        description_en=course.description_en,
        description_ar=course.description_ar,
        lessons=outline,
    )
