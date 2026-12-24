"""Endpoints of recorded-course lessons (#14): admin editing, and the protected stream.

Every request for a playlist or the key checks the enrollment and the release
date again, so cancelling an enrollment stops playback within minutes.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.storage import Storage
from edurima.modules.admin.service import record as audit
from edurima.modules.admin.service import snapshot
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal, require_role
from edurima.modules.learning import lessons
from edurima.modules.media import streams

router = APIRouter()
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
Title = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]


# --- Student: the stream ---------------------------------------------------------------------
@router.get("/lessons/{lesson_id}/stream/key", tags=["lessons"], response_class=Response)
async def lesson_key(lesson_id: UUID, user: CurrentUser, session: ReadSession) -> Response:
    """The key that decrypts the lesson's segments."""
    lesson = await lessons.get_streamable(session, lesson_id, user_id=user.user_id, role=user.role)
    return streams.key_response(await streams.get_playable(session, lesson.video_id))


@router.get(
    "/lessons/{lesson_id}/stream/{playlist}.m3u8", tags=["lessons"], response_class=Response
)
async def lesson_playlist(
    lesson_id: UUID,
    playlist: str,
    user: CurrentUser,
    session: ReadSession,
    storage: Storage,
    settings: AppSettings,
) -> Response:
    """``master.m3u8`` lists the qualities; ``720p.m3u8`` lists signed segments.

    The segment addresses work for ``MEDIA_URL_TTL_SECONDS``: ask again before.
    """
    lesson = await lessons.get_streamable(session, lesson_id, user_id=user.user_id, role=user.role)
    video = await streams.get_playable(session, lesson.video_id)
    return await streams.playlist_response(storage, settings, video, playlist, viewer=user.user_id)


# --- Admin -----------------------------------------------------------------------------------
class AdminLessonIn(BaseModel):
    """A new lesson."""

    title_en: Title
    title_ar: Title
    video_id: UUID | None = None
    release_at: AwareDatetime | None = None
    # Plays only in our apps (#170).
    app_only: bool = False


class AdminLessonPatch(BaseModel):
    """Fields to change; the ones left out stay."""

    title_en: Title = ""
    title_ar: Title = ""
    video_id: UUID | None = None
    release_at: AwareDatetime | None = None
    app_only: bool = False


class FromCohortIn(BaseModel):
    """The live group whose recordings become lessons."""

    cohort_id: UUID


class AdminLessonOut(BaseModel):
    """One lesson with the state of its video."""

    id: UUID
    position: int
    title_en: str
    title_ar: str
    release_at: AwareDatetime | None
    app_only: bool
    video_id: UUID | None
    video_title: str | None
    # uploading, uploaded, processing, ready or failed; null without a video.
    video_status: str | None


class OrderIn(BaseModel):
    """Every lesson of the course, in the new order."""

    lesson_ids: list[UUID] = Field(max_length=500)


class DripIn(BaseModel):
    """Open the lessons one by one, or (without a start) all at once."""

    starts_at: AwareDatetime | None
    every_days: int = Field(default=7, ge=1, le=60)


async def _list(session: AsyncSession, course_id: UUID) -> list[AdminLessonOut]:
    """The course's lessons with their videos."""
    rows = await lessons.list_lessons(session, course_id)
    videos = await streams.get_summaries(session, {r.video_id for r in rows if r.video_id})
    out = []
    for row in rows:
        video = videos.get(row.video_id) if row.video_id else None
        out.append(
            AdminLessonOut(
                id=row.id,
                position=row.position,
                title_en=row.title_en,
                title_ar=row.title_ar,
                release_at=row.release_at,
                app_only=row.app_only,
                video_id=row.video_id,
                video_title=video.title if video else None,
                video_status=video.status if video else None,
            )
        )
    return out


@router.get("/admin/courses/{course_id}/lessons", tags=["admin"])
async def admin_lessons(
    course_id: UUID, _: AdminUser, session: ReadSession
) -> list[AdminLessonOut]:
    """The lessons of a recorded course, in order."""
    return await _list(session, course_id)


@router.post(
    "/admin/courses/{course_id}/lessons", tags=["admin"], status_code=status.HTTP_201_CREATED
)
async def admin_add_lesson(
    course_id: UUID,
    body: AdminLessonIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
) -> list[AdminLessonOut]:
    """Add a lesson at the end; audited."""
    fields = body.model_dump()
    lesson = await lessons.add_lesson(session, course_id, fields)
    await audit(
        session,
        request,
        admin,
        action="lesson.create",
        target_type="lesson",
        target_id=lesson.id,
        after={"course_id": str(course_id), **snapshot(lesson, fields)},
    )
    return await _list(session, course_id)


@router.patch("/admin/lessons/{lesson_id}", tags=["admin"])
async def admin_update_lesson(
    lesson_id: UUID,
    body: AdminLessonPatch,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
) -> list[AdminLessonOut]:
    """Change a lesson; audited."""
    changes = body.model_dump(exclude_unset=True)
    lesson = await lessons.get_lesson(session, lesson_id)
    before = snapshot(lesson, changes)
    await lessons.update_lesson(session, lesson, changes)
    await audit(
        session,
        request,
        admin,
        action="lesson.update",
        target_type="lesson",
        target_id=lesson.id,
        before=before,
        after=snapshot(lesson, changes),
    )
    return await _list(session, lesson.course_id)


@router.delete("/admin/lessons/{lesson_id}", tags=["admin"])
async def admin_delete_lesson(
    lesson_id: UUID, admin: AdminUser, request: Request, session: WriteSession
) -> list[AdminLessonOut]:
    """Delete a lesson (its video stays in the library); audited."""
    lesson = await lessons.get_lesson(session, lesson_id)
    course_id = lesson.course_id
    await audit(
        session,
        request,
        admin,
        action="lesson.delete",
        target_type="lesson",
        target_id=lesson.id,
        before={"course_id": str(course_id), "title_en": lesson.title_en},
    )
    await lessons.delete_lesson(session, lesson)
    return await _list(session, course_id)


@router.put("/admin/courses/{course_id}/lessons/order", tags=["admin"])
async def admin_order_lessons(
    course_id: UUID, body: OrderIn, _: AdminUser, session: WriteSession
) -> list[AdminLessonOut]:
    """Put the lessons in a new order."""
    await lessons.reorder(session, course_id, body.lesson_ids)
    return await _list(session, course_id)


@router.put("/admin/courses/{course_id}/lessons/release", tags=["admin"])
async def admin_release_lessons(
    course_id: UUID,
    body: DripIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
) -> list[AdminLessonOut]:
    """Set every release date at once (weekly drip); audited on the course."""
    await lessons.set_drip(session, course_id, starts_at=body.starts_at, every_days=body.every_days)
    await audit(
        session,
        request,
        admin,
        action="lesson.release",
        target_type="course",
        target_id=course_id,
        after=body.model_dump(mode="json"),
    )
    return await _list(session, course_id)


@router.post("/admin/courses/{course_id}/lessons/from-cohort", tags=["admin"])
async def admin_lessons_from_cohort(
    course_id: UUID,
    body: FromCohortIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
) -> list[AdminLessonOut]:
    """Turn a live group's recordings into lessons (#30); audited on the course."""
    added = await lessons.add_recordings(session, storage, course_id, body.cohort_id)
    await audit(
        session,
        request,
        admin,
        action="lesson.import",
        target_type="course",
        target_id=course_id,
        after={"cohort_id": str(body.cohort_id), "lessons": added},
    )
    return await _list(session, course_id)
