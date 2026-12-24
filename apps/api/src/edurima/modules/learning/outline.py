"""The public outline of a recorded course (#30, #403).

Lesson titles, lengths and opening dates are public, so people see what they
buy. Videos, files and their ids are not here. Both catalogs use it: the
adults' one and Edurima NextGen.
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.modules.catalog.service import CourseInfo
from edurima.modules.learning import lessons
from edurima.modules.media.streams import get_summaries


class OutlineLessonOut(BaseModel):
    """One line of the course outline."""

    position: int
    title_en: str
    title_ar: str
    # Null until the video is ready.
    duration_seconds: float | None
    # Null when it is open from the start.
    release_at: datetime | None
    # Plays only in our apps, so people know before they buy (#170).
    app_only: bool


async def list_outline(session: AsyncSession, course: CourseInfo) -> list[OutlineLessonOut]:
    """The lessons of a course, in order; empty until the first one is added."""
    found = await lessons.list_lessons(session, course.id)
    videos = await get_summaries(session, {x.video_id for x in found if x.video_id})
    rows = []
    for lesson in found:
        video = videos.get(lesson.video_id) if lesson.video_id else None
        rows.append(
            OutlineLessonOut(
                position=lesson.position,
                title_en=lesson.title_en,
                title_ar=lesson.title_ar,
                duration_seconds=video.duration_seconds if video else None,
                release_at=lesson.release_at,
                app_only=lessons.is_app_only(lesson, course),
            )
        )
    return rows
