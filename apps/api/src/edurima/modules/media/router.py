"""Admin endpoints of course videos (#13). The files go straight to storage."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.storage import Storage
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, Principal, require_role
from edurima.modules.media import streams, videos
from edurima.modules.media.models import Video

router = APIRouter(prefix="/admin/videos", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
VideoStatus = Literal["uploading", "uploaded", "processing", "ready", "failed"]


class VideoIn(BaseModel):
    """The file an admin is about to upload."""

    title: Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
    size: int = Field(ge=1)


class VideoOut(BaseModel):
    """One video of the library."""

    id: UUID
    created_at: datetime
    title: str
    status: VideoStatus
    # Why it failed: unsupported_file, incomplete_upload, transcoder_crashed or internal.
    error: str | None
    source_bytes: int
    duration_seconds: float | None
    # Heights students can choose from, e.g. [360, 720, 1080].
    qualities: list[int]


class UploadOut(BaseModel):
    """How to cut the file: every part has ``part_bytes``, except the last."""

    video: VideoOut
    part_bytes: int
    part_count: int


class PartsIn(BaseModel):
    """The parts the browser is about to send."""

    numbers: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=20)


class PartOut(BaseModel):
    """Where to ``PUT`` one part."""

    number: int
    url: str


def _out(video: Video) -> VideoOut:
    """One row for the admin pages."""
    return VideoOut.model_validate(
        {
            "id": video.id,
            "created_at": video.created_at,
            "title": video.title,
            "status": video.status,
            "error": video.error,
            "source_bytes": video.source_bytes,
            "duration_seconds": video.duration_seconds,
            "qualities": [r["height"] for r in video.renditions or []],
        }
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def admin_start_video(
    body: VideoIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> UploadOut:
    """Start uploading an MP4 in parts; audited."""
    video = await videos.start_upload(
        session, storage, settings, title=body.title.strip(), size=body.size
    )
    await audit(
        session,
        request,
        admin,
        action="video.create",
        target_type="video",
        target_id=video.id,
        after={"title": video.title, "size": video.source_bytes},
    )
    return UploadOut(
        video=_out(video),
        part_bytes=videos.PART_BYTES,
        part_count=videos.part_count(video.source_bytes),
    )


@router.get("")
async def admin_videos(
    _: AdminUser,
    session: ReadSession,
    before: Annotated[UUID | None, Query(description="Last id of the previous page")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[VideoOut]:
    """The video library, newest first."""
    return [_out(v) for v in await videos.list_videos(session, limit=limit, before_id=before)]


@router.post("/{video_id}/parts")
async def admin_video_parts(
    video_id: UUID, body: PartsIn, _: AdminUser, session: WriteSession, storage: Storage
) -> list[PartOut]:
    """Upload URLs for the next parts (ask again for a part that failed)."""
    video = await videos.get_video(session, video_id)
    urls = videos.part_urls(video, storage, body.numbers)
    return [PartOut(number=number, url=url) for number, url in zip(body.numbers, urls, strict=True)]


@router.post("/{video_id}/complete")
async def admin_finish_video(
    video_id: UUID, _: AdminUser, session: WriteSession, storage: Storage
) -> VideoOut:
    """Every part is sent: queue the video for transcoding."""
    video = await videos.get_video(session, video_id, lock=True)
    await videos.finish_upload(video, storage)
    return _out(video)


@router.post("/{video_id}/retry")
async def admin_retry_video(video_id: UUID, _: AdminUser, session: WriteSession) -> VideoOut:
    """Transcode a failed video again."""
    video = await videos.get_video(session, video_id, lock=True)
    videos.retry(video)
    return _out(video)


@router.delete("/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_video(
    video_id: UUID, admin: AdminUser, request: Request, session: WriteSession, storage: Storage
) -> None:
    """Delete a video and all its files; audited."""
    video = await videos.get_video(session, video_id, lock=True)
    await audit(
        session,
        request,
        admin,
        action="video.delete",
        target_type="video",
        target_id=video.id,
        before={"title": video.title, "status": video.status},
    )
    await videos.delete_video(session, storage, video)


# --- Preview (#14): the same stream students get, for checking a video before publishing -----
@router.get("/{video_id}/stream/key", response_class=Response)
async def admin_stream_key(video_id: UUID, _: AdminUser, session: ReadSession) -> Response:
    """The key of the segments."""
    return streams.key_response(await videos.get_video(session, video_id))


@router.get("/{video_id}/stream/{playlist}.m3u8", response_class=Response)
async def admin_stream_playlist(
    video_id: UUID,
    playlist: str,
    admin: AdminUser,
    session: ReadSession,
    storage: Storage,
    settings: AppSettings,
) -> Response:
    """``master.m3u8`` lists the qualities; ``720p.m3u8`` lists signed segments."""
    video = await videos.get_video(session, video_id)
    return await streams.playlist_response(storage, settings, video, playlist, viewer=admin.user_id)
