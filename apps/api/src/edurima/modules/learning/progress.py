"""A student's recorded courses and how far they got (#15)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.learning.lessons import is_app_only, is_released, list_lessons
from edurima.modules.learning.models import Lesson, LessonProgress
from edurima.modules.learning.service import list_user_courses
from edurima.modules.media.streams import get_summaries

# Watching this share of a lesson completes it: few people watch the goodbye.
DONE_AT = 0.9


@dataclass(frozen=True)
class LessonView:
    """One lesson as its student sees it."""

    lesson: Lesson
    released: bool
    # The video can be played on the web (it is processed, open and not app-only).
    playable: bool
    app_only: bool
    duration_seconds: float | None
    position_seconds: int
    # When it was completed; None until then.
    completed_at: datetime | None

    @property
    def completed(self) -> bool:
        """Watched to (almost) the end, or marked as done."""
        return self.completed_at is not None


@dataclass(frozen=True)
class CourseView:
    """A course with its lessons and the student's progress."""

    course: CourseInfo
    lessons: list[LessonView]

    @property
    def done(self) -> int:
        """How many lessons are complete."""
        return sum(view.completed for view in self.lessons)

    @property
    def percent(self) -> int:
        """Share of the lessons that are complete; 100 only when all of them are."""
        return self.done * 100 // len(self.lessons) if self.lessons else 0

    @property
    def next_lesson(self) -> LessonView | None:
        """The first playable lesson that is not complete (or the first one again)."""
        playable = [view for view in self.lessons if view.playable]
        return next((v for v in playable if not v.completed), playable[0] if playable else None)


async def course_view(session: AsyncSession, course: CourseInfo, user_id: UUID) -> CourseView:
    """One course with the user's progress; the caller has checked access."""
    lessons = await list_lessons(session, course.id)
    videos = await get_summaries(session, {x.video_id for x in lessons if x.video_id})
    rows = await session.scalars(
        select(LessonProgress).where(
            LessonProgress.tenant_id == current_tenant(),
            LessonProgress.user_id == user_id,
            LessonProgress.lesson_id.in_([x.id for x in lessons]),
        )
    )
    progress = {row.lesson_id: row for row in rows}
    now = datetime.now(UTC)
    views = []
    for lesson in lessons:
        video = videos.get(lesson.video_id) if lesson.video_id else None
        row = progress.get(lesson.id)
        released = is_released(lesson, now)
        app_only = is_app_only(lesson, course)
        views.append(
            LessonView(
                lesson=lesson,
                released=released,
                playable=released
                and not app_only
                and video is not None
                and video.status == "ready",
                app_only=app_only,
                duration_seconds=video.duration_seconds if video else None,
                position_seconds=row.position_seconds if row else 0,
                completed_at=row.completed_at if row else None,
            )
        )
    return CourseView(course, views)


async def my_courses(session: AsyncSession, user_id: UUID) -> list[CourseView]:
    """Every recorded course of the user: newest purchase first, then their classes'."""
    ids = await list_user_courses(session, user_id)
    courses = await get_courses(session, set(ids))
    # A class can study a live course too; that one has no lessons to list.
    recorded = [courses[i] for i in ids if i in courses and courses[i].kind == "recorded"]
    # A student owns a handful of courses, so one small set of queries each is fine.
    return [await course_view(session, course, user_id) for course in recorded]


async def completed_by(
    session: AsyncSession, user_ids: set[UUID], course_ids: set[UUID]
) -> dict[tuple[UUID, UUID], tuple[int, datetime]]:
    """(student, course): how many lessons are complete, and when they last watched (#384).

    Students who never opened a lesson of the course are missing.
    """
    rows = await session.execute(
        select(
            LessonProgress.user_id,
            Lesson.course_id,
            func.count(LessonProgress.completed_at),
            func.max(LessonProgress.updated_at),
        )
        .join(Lesson, Lesson.id == LessonProgress.lesson_id)
        .where(
            LessonProgress.tenant_id == current_tenant(),
            LessonProgress.user_id.in_(user_ids),
            Lesson.course_id.in_(course_ids),
        )
        .group_by(LessonProgress.user_id, Lesson.course_id)
    )
    return {(user_id, course_id): (done, last) for user_id, course_id, done, last in rows}


async def save_progress(
    session: AsyncSession,
    lesson: Lesson,
    user_id: UUID,
    *,
    position_seconds: int | None,
    completed: bool | None,
) -> LessonProgress:
    """Remember the position and whether the lesson is complete.

    Watching ``DONE_AT`` of the video completes the lesson. A completed lesson
    stays complete when it is watched again; only ``completed=False`` reopens it.
    """
    video = (
        (await get_summaries(session, {lesson.video_id})).get(lesson.video_id)
        if lesson.video_id
        else None
    )
    duration = video.duration_seconds if video else None
    if position_seconds is not None and duration:
        position_seconds = min(position_seconds, int(duration))
        if completed is None and position_seconds >= duration * DONE_AT:
            completed = True

    values: dict[str, object] = {"updated_at": func.now()}
    if position_seconds is not None:
        values["position_seconds"] = position_seconds
    if completed is not None:
        # Keep the first completion date.
        values["completed_at"] = (
            func.coalesce(LessonProgress.completed_at, func.now()) if completed else None
        )
    # One statement, so two open tabs can't collide.
    row: LessonProgress | None = await session.scalar(
        insert(LessonProgress)
        .values(
            tenant_id=current_tenant(),
            user_id=user_id,
            lesson_id=lesson.id,
            position_seconds=position_seconds or 0,
            completed_at=func.now() if completed else None,
        )
        .on_conflict_do_update(index_elements=["user_id", "lesson_id"], set_=values)
        .returning(LessonProgress),
        execution_options={"populate_existing": True},
    )
    assert row is not None  # noqa: S101 (an upsert always returns its row)
    return row
