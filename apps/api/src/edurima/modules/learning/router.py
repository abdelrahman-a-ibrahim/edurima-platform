"""The student's recorded courses, lessons and progress (#15)."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import NotFoundError
from edurima.modules.auth.deps import CurrentUser
from edurima.modules.catalog.service import get_courses
from edurima.modules.learning import lessons, progress
from edurima.modules.learning.service import has_course_access
from edurima.modules.points.service import award

router = APIRouter(tags=["lessons"])


class MyCourseOut(BaseModel):
    """A course on the student's dashboard."""

    id: UUID
    slug: str
    title_en: str
    title_ar: str
    lessons_total: int
    lessons_done: int
    percent: int
    # Where "Continue" goes; null while no lesson can be played.
    next_lesson_id: UUID | None


class MyLessonOut(BaseModel):
    """One lesson in the course's list."""

    id: UUID
    position: int
    title_en: str
    title_ar: str
    released: bool
    release_at: datetime | None
    # False while locked, while its video is still being prepared, or when app-only.
    playable: bool
    # Plays only in our apps (#170).
    app_only: bool
    duration_seconds: float | None
    position_seconds: int
    completed: bool


class MyCourseDetailOut(MyCourseOut):
    """The course page: every lesson, locked ones included."""

    lessons: list[MyLessonOut]


class ProgressIn(BaseModel):
    """Where the student is, or an explicit "complete" / "not complete"."""

    position_seconds: int | None = Field(default=None, ge=0, le=86_400)
    completed: bool | None = None


class ProgressOut(BaseModel):
    """What is stored now."""

    position_seconds: int
    completed: bool


def _summary(view: progress.CourseView) -> MyCourseOut:
    """The dashboard card of a course."""
    following = view.next_lesson
    return MyCourseOut(
        id=view.course.id,
        slug=view.course.slug,
        title_en=view.course.title_en,
        title_ar=view.course.title_ar,
        lessons_total=len(view.lessons),
        lessons_done=view.done,
        percent=view.percent,
        next_lesson_id=following.lesson.id if following else None,
    )


@router.get("/me/courses")
async def my_courses(user: CurrentUser, session: ReadSession) -> list[MyCourseOut]:
    """The student's recorded courses with their progress."""
    return [_summary(view) for view in await progress.my_courses(session, user.user_id)]


@router.get("/me/courses/{course_id}")
async def my_course(course_id: UUID, user: CurrentUser, session: ReadSession) -> MyCourseDetailOut:
    """One course with its lessons. Admins see any course, as a student would."""
    if user.role != "admin" and not await has_course_access(session, user.user_id, course_id):
        raise NotFoundError("Course not found.")
    courses = await get_courses(session, {course_id})
    if course_id not in courses or courses[course_id].kind != "recorded":
        raise NotFoundError("Course not found.")
    view = await progress.course_view(session, courses[course_id], user.user_id)
    return MyCourseDetailOut(
        **_summary(view).model_dump(),
        lessons=[
            MyLessonOut(
                id=v.lesson.id,
                position=v.lesson.position,
                title_en=v.lesson.title_en,
                title_ar=v.lesson.title_ar,
                released=v.released,
                release_at=v.lesson.release_at,
                playable=v.playable,
                app_only=v.app_only,
                duration_seconds=v.duration_seconds,
                position_seconds=v.position_seconds,
                completed=v.completed,
            )
            for v in view.lessons
        ],
    )


@router.put("/lessons/{lesson_id}/progress")
async def save_lesson_progress(
    lesson_id: UUID, body: ProgressIn, user: CurrentUser, session: WriteSession
) -> ProgressOut:
    """Save the position (the player sends it while playing) or mark the lesson."""
    lesson = await lessons.get_watchable(session, lesson_id, user_id=user.user_id, role=user.role)
    row = await progress.save_progress(
        session,
        lesson,
        user.user_id,
        position_seconds=body.position_seconds,
        completed=body.completed,
    )
    # Both are this moment's time only when the lesson was completed just now (#377).
    if row.completed_at is not None and row.completed_at == row.updated_at:
        await award(session, user.user_id, "lesson", lesson.id)
    return ProgressOut(
        position_seconds=row.position_seconds, completed=row.completed_at is not None
    )
