"""Lessons of recorded courses (#14): order, release dates and who may watch."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.cohorts.service import get_cohort, list_recordings
from edurima.modules.learning.models import Lesson
from edurima.modules.learning.service import has_course_access
from edurima.modules.media.service import lesson_prefix
from edurima.modules.media.streams import get_summaries
from edurima.modules.media.videos import delete_files_later, from_stored_file


def is_released(lesson: Lesson, now: datetime | None = None) -> bool:
    """Whether students can watch it already."""
    return lesson.release_at is None or lesson.release_at <= (now or datetime.now(UTC))


def is_app_only(lesson: Lesson, course: CourseInfo) -> bool:
    """Whether the lesson plays only in our apps: its own choice, or its course's (#170)."""
    return lesson.app_only or course.app_only


async def _check_course(session: AsyncSession, course_id: UUID) -> None:
    """Lessons belong to recorded courses only."""
    course = (await get_courses(session, {course_id})).get(course_id)
    if course is None:
        raise NotFoundError("Course not found.")
    if course.kind != "recorded":
        raise ConflictError("Only recorded courses have lessons.", reason="not_recorded")


async def lesson_counts(session: AsyncSession, course_ids: set[UUID]) -> dict[UUID, int]:
    """How many lessons each course has; courses without any are missing."""
    rows = await session.execute(
        select(Lesson.course_id, func.count())
        .where(Lesson.tenant_id == current_tenant(), Lesson.course_id.in_(course_ids))
        .group_by(Lesson.course_id)
    )
    return {course_id: count for course_id, count in rows}


def has_prices(course: CourseInfo) -> bool:
    """Whether the course has a price in both currencies."""
    return course.price_egp_minor > 0 and course.price_usd_minor > 0


async def get_course_on_sale(session: AsyncSession, course_id: UUID) -> CourseInfo:
    """A recorded course people can buy: published, with at least one lesson.

    One for ages 9 to 17 also needs its prices, like a live group: its page is
    shown before they are set, and nobody should get it free by accident (#403).

    Raises:
        NotFoundError: Anything else, told the same way.
    """
    course = (await get_courses(session, {course_id})).get(course_id)
    if (
        course is None
        or course.kind != "recorded"
        or course.status != "published"
        or (course.audience == "young" and not has_prices(course))
        or not await lesson_counts(session, {course_id})
    ):
        raise NotFoundError("Course not found.")
    return course


async def _check_video(session: AsyncSession, video_id: UUID | None) -> None:
    """The video must be in this tenant's library (it may still be processing)."""
    if video_id is not None and not await get_summaries(session, {video_id}):
        raise BadRequestError("Unknown video.", reason="unknown_video")


async def list_lessons(session: AsyncSession, course_id: UUID) -> list[Lesson]:
    """The course's lessons in order."""
    rows = await session.scalars(
        select(Lesson)
        .where(Lesson.tenant_id == current_tenant(), Lesson.course_id == course_id)
        .order_by(Lesson.position)
    )
    return list(rows)


async def get_lesson(session: AsyncSession, lesson_id: UUID) -> Lesson:
    """One lesson of the current tenant."""
    lesson = await session.scalar(
        select(Lesson).where(Lesson.tenant_id == current_tenant(), Lesson.id == lesson_id)
    )
    if lesson is None:
        raise NotFoundError("Lesson not found.")
    return lesson


async def get_watchable(
    session: AsyncSession, lesson_id: UUID, *, user_id: UUID, role: str
) -> Lesson:
    """The lesson, if this person may watch it now.

    Raises:
        NotFoundError: No such lesson, or not enrolled (told the same way, so
            ids can't be probed).
        ForbiddenError: Enrolled, but the lesson opens later.
    """
    lesson = await get_lesson(session, lesson_id)
    if role == "admin":
        return lesson
    if not await has_course_access(session, user_id, lesson.course_id):
        raise NotFoundError("Lesson not found.")
    if not is_released(lesson):
        assert lesson.release_at is not None  # noqa: S101 (is_released checked it)
        raise ForbiddenError(
            "This lesson opens later.",
            reason="lesson_locked",
            release_at=lesson.release_at.isoformat(),
        )
    return lesson


async def get_streamable(
    session: AsyncSession, lesson_id: UUID, *, user_id: UUID, role: str
) -> Lesson:
    """The lesson, if its video may play in this client (#170).

    Asks everything ``get_watchable`` asks, and refuses app-only lessons. Admins
    can still preview those.

    Raises:
        ForbiddenError: ``app_only``. No client passes yet: the apps (#162, #167)
            will need a proof the server can check. A header or a user agent is not
            one, because any browser can send it.
    """
    lesson = await get_watchable(session, lesson_id, user_id=user_id, role=role)
    if role != "admin":
        course = (await get_courses(session, {lesson.course_id}))[lesson.course_id]
        if is_app_only(lesson, course):
            raise ForbiddenError("This lesson plays only in the app.", reason="app_only")
    return lesson


# --- Admin ----------------------------------------------------------------------------------
async def add_lesson(session: AsyncSession, course_id: UUID, fields: dict[str, Any]) -> Lesson:
    """Add a lesson at the end of the course."""
    await _check_course(session, course_id)
    await _check_video(session, fields.get("video_id"))
    last = await session.scalar(
        select(func.max(Lesson.position)).where(
            Lesson.tenant_id == current_tenant(), Lesson.course_id == course_id
        )
    )
    lesson = Lesson(
        tenant_id=current_tenant(), course_id=course_id, position=(last or 0) + 1, **fields
    )
    session.add(lesson)
    await session.flush()
    return lesson


async def add_recordings(
    session: AsyncSession, storage: ObjectStorage, course_id: UUID, cohort_id: UUID
) -> int:
    """Add every recorded lecture of a live group as a lesson (#30).

    Safe to repeat: lectures whose recording is already in the course are
    skipped, so later recordings can be added the same way.

    Returns:
        How many lessons were added.
    """
    await _check_course(session, course_id)
    # An app-only live course keeps that protection in its recorded copy (#170).
    group = await get_cohort(session, cohort_id)
    source = (await get_courses(session, {group.course_id}))[group.course_id]
    recordings = await list_recordings(session, cohort_id)
    if not recordings:
        raise ConflictError("This group has no recordings yet.", reason="no_recordings")
    used = {lesson.video_id for lesson in await list_lessons(session, course_id)}
    added = 0
    for recording in recordings:
        video = await from_stored_file(
            session, storage, title=recording.title_en, key=recording.key
        )
        if video is None or video.id in used:
            continue
        titles = {"title_en": recording.title_en, "title_ar": recording.title_ar}
        await add_lesson(
            session, course_id, {**titles, "video_id": video.id, "app_only": source.app_only}
        )
        added += 1
    return added


async def update_lesson(session: AsyncSession, lesson: Lesson, changes: dict[str, Any]) -> None:
    """Change a lesson's texts, video, release date or app-only choice."""
    if "video_id" in changes:
        await _check_video(session, changes["video_id"])
    for key, value in changes.items():
        setattr(lesson, key, value)
    await session.flush()


async def reorder(session: AsyncSession, course_id: UUID, ids: list[UUID]) -> None:
    """Put the lessons in this order; it must name each of them once."""
    lessons = {lesson.id: lesson for lesson in await list_lessons(session, course_id)}
    if len(ids) != len(lessons) or set(ids) != lessons.keys():
        raise ConflictError("The lessons changed. Reload the page.", reason="lessons_changed")
    for position, lesson_id in enumerate(ids, start=1):
        lessons[lesson_id].position = position
    await session.flush()


async def delete_lesson(session: AsyncSession, lesson: Lesson) -> None:
    """Remove a lesson with its attachments; its video stays in the library."""
    await delete_files_later(session, lesson_prefix(lesson.tenant_id, lesson.id))
    await session.delete(lesson)
    await session.flush()
    for position, other in enumerate(await list_lessons(session, lesson.course_id), start=1):
        other.position = position
    await session.flush()


async def set_drip(
    session: AsyncSession, course_id: UUID, *, starts_at: datetime | None, every_days: int
) -> None:
    """Open the first lesson at ``starts_at`` and one more every ``every_days`` days.

    Without a start, every lesson is open at once.
    """
    for lesson in await list_lessons(session, course_id):
        wait = timedelta(days=every_days * (lesson.position - 1))
        lesson.release_at = starts_at + wait if starts_at is not None else None
    await session.flush()
