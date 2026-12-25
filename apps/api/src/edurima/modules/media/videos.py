"""Life of a course video: upload in parts, transcoding claim, result, deletion (#13).

The transcoder (``edurima.transcoder``) is a separate process that can take an
hour per video, longer than a job of the queue may run. It claims a video for a
few minutes at a time and keeps renewing the claim. When it dies, the claim runs
out and the next run starts again. Every write checks the claim, so a run that
was replaced can never overwrite the newer one.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import CursorResult, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.ids import new_id
from edurima.core.queue.jobs import enqueue_job
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.media.models import Video

SOURCE_TYPE = "video/mp4"
# S3 allows 10,000 parts of 5 MiB to 5 GiB. At 64 MiB a lost connection repeats little.
PART_BYTES = 64 * 1024**2
# How long the browser has to start sending a part; it asks for URLs in small groups.
PART_URL_TTL_SECONDS = 3600
# A claim lasts this long without being renewed.
CLAIM = timedelta(minutes=5)
# A video that kills the transcoder this many times is given up.
MAX_ATTEMPTS = 3
DELETE_JOB = "media.delete_video_files"


@dataclass(frozen=True)
class Work:
    """What a transcoder run needs to know about its video."""

    video_id: UUID
    claim_id: UUID
    source_key: str
    # Every run writes to its own folder, so runs never mix their segments.
    output_prefix: str


def video_prefix(tenant_id: UUID, video_id: UUID) -> str:
    """Folder of everything that belongs to one video."""
    return f"tenants/{tenant_id}/videos/{video_id}/"


def part_count(size: int) -> int:
    """How many parts a file of ``size`` bytes needs."""
    return math.ceil(size / PART_BYTES)


# --- Upload -----------------------------------------------------------------------------
async def start_upload(
    session: AsyncSession, storage: ObjectStorage, settings: Settings, *, title: str, size: int
) -> Video:
    """Create the video and open its upload in parts."""
    if not 0 < size <= settings.video_max_bytes:
        raise BadRequestError("The video is too large.", reason="video_too_large")
    video_id = new_id()
    key = f"{video_prefix(current_tenant(), video_id)}source.mp4"
    video = Video(
        id=video_id,
        tenant_id=current_tenant(),
        title=title,
        source_key=key,
        source_bytes=size,
        upload_id=await storage.create_multipart(key, content_type=SOURCE_TYPE),
    )
    session.add(video)
    await session.flush()
    return video


async def from_stored_file(
    session: AsyncSession, storage: ObjectStorage, *, title: str, key: str
) -> Video | None:
    """Make a video from an MP4 that is already in private storage (#30).

    The file is not copied and stays with its owner (a lecture): deleting the
    video later leaves it. A file that already has a video returns that one.
    ``None`` means the file is gone.
    """
    known: Video | None = await session.scalar(
        select(Video)
        .where(Video.tenant_id == current_tenant(), Video.source_key == key)
        .order_by(Video.id)
        .limit(1)
    )
    if known is not None:
        return known
    info = await storage.head(key)
    if info is None:
        return None
    video = Video(
        tenant_id=current_tenant(),
        title=title,
        source_key=key,
        source_bytes=info.size,
        # Nothing to upload: the transcoder takes it from here.
        status="uploaded",
    )
    session.add(video)
    await session.flush()
    return video


async def get_video(session: AsyncSession, video_id: UUID, *, lock: bool = False) -> Video:
    """One video of the current tenant."""
    query = select(Video).where(Video.tenant_id == current_tenant(), Video.id == video_id)
    video = await session.scalar(query.with_for_update() if lock else query)
    if video is None:
        raise NotFoundError("Video not found.")
    return video


async def find_marked(session: AsyncSession, video_id: UUID) -> Video | None:
    """A video of any tenant, for the tool that traces leaks (#165)."""
    return await session.get(Video, video_id)


async def list_videos(
    session: AsyncSession, *, limit: int, before_id: UUID | None = None
) -> list[Video]:
    """Videos, newest first; ``before_id`` continues a page."""
    query = select(Video).where(Video.tenant_id == current_tenant())
    if before_id is not None:
        query = query.where(Video.id < before_id)
    return list(await session.scalars(query.order_by(Video.id.desc()).limit(limit)))


def part_urls(video: Video, storage: ObjectStorage, numbers: list[int]) -> list[str]:
    """Upload URLs for some parts of an open upload."""
    if video.status != "uploading" or video.upload_id is None:
        raise ConflictError("This upload is finished.", reason="upload_finished")
    if any(not 1 <= number <= part_count(video.source_bytes) for number in numbers):
        raise BadRequestError("This part does not belong to the upload.")
    return [
        storage.presign_part(
            video.source_key, video.upload_id, number, expires_in=PART_URL_TTL_SECONDS
        )
        for number in numbers
    ]


async def finish_upload(video: Video, storage: ObjectStorage) -> None:
    """Join the parts and hand the video to the transcoder. Safe to call twice."""
    if video.status != "uploading" or video.upload_id is None:
        return
    await storage.complete_multipart(video.source_key, video.upload_id)
    info = await storage.head(video.source_key)
    if info is None or info.size != video.source_bytes:
        # The parts are joined and gone, so the only way on is a new upload.
        video.status, video.error, video.upload_id = "failed", "incomplete_upload", None
        return
    video.status, video.upload_id = "uploaded", None


def retry(video: Video) -> None:
    """Give a failed video another try with the file it already has."""
    if video.status != "failed" or video.error == "incomplete_upload":
        raise ConflictError("Upload the video again.", reason="video_not_retryable")
    video.status, video.error, video.attempts = "uploaded", None, 0


async def delete_files_later(session: AsyncSession, prefix: str) -> None:
    """Delete a folder in the background, if this transaction commits.

    It happens twice, an hour apart: an upload that was still running (a
    transcoder, a browser) may have finished after the first time.
    """
    for delay in (timedelta(), timedelta(hours=1)):
        await enqueue_job(session, DELETE_JOB, {"prefix": prefix}, run_at=datetime.now(UTC) + delay)


async def delete_video(session: AsyncSession, storage: ObjectStorage, video: Video) -> None:
    """Delete the video; its files follow in the background.

    A transcoder that is still running loses its claim and stops.
    """
    prefix = video_prefix(video.tenant_id, video.id)
    source_key, upload_id = video.source_key, video.upload_id
    try:
        await session.delete(video)
        await session.flush()
    except IntegrityError as error:
        # A foreign key still points here (the savepoint of the request is rolled back).
        raise ConflictError("A lesson uses this video.", reason="video_in_use") from error
    if upload_id is not None:
        await storage.abort_multipart(source_key, upload_id)
    await delete_files_later(session, prefix)


async def drop_abandoned_uploads(
    session: AsyncSession, storage: ObjectStorage, settings: Settings
) -> int:
    """Delete uploads nobody finished: their parts cost storage."""
    cutoff = datetime.now(UTC) - timedelta(hours=settings.video_upload_expiry_hours)
    videos = await session.scalars(
        select(Video)
        .where(Video.status == "uploading", Video.created_at < cutoff)
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    count = 0
    for video in videos:
        if video.upload_id is not None:
            await storage.abort_multipart(video.source_key, video.upload_id)
        # The parts may have been joined just before the API stopped.
        await storage.delete(video.source_key)
        await session.delete(video)
        count += 1
    return count


# --- Transcoder -------------------------------------------------------------------------
async def claim(session: AsyncSession) -> Work | None:
    """Take the next waiting video (or one whose run died), in any tenant."""
    now = datetime.now(UTC)
    # Give up on videos that ended every run they had.
    await session.execute(
        update(Video)
        .where(
            Video.status == "processing",
            Video.claimed_until < now,
            Video.attempts >= MAX_ATTEMPTS,
        )
        .values(status="failed", error="transcoder_crashed", claim_id=None, claimed_until=None)
    )
    video = await session.scalar(
        select(Video)
        .where(
            or_(
                Video.status == "uploaded",
                (Video.status == "processing") & (Video.claimed_until < now),
            )
        )
        .order_by(Video.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if video is None:
        return None
    claim_id = new_id()
    video.status, video.error = "processing", None
    video.claim_id, video.claimed_until = claim_id, now + CLAIM
    video.attempts += 1
    await session.flush()
    return Work(
        video_id=video.id,
        claim_id=claim_id,
        source_key=video.source_key,
        output_prefix=f"{video_prefix(video.tenant_id, video.id)}hls/{claim_id}/",
    )


async def _update_claimed(session: AsyncSession, work: Work, **values: Any) -> bool:
    """Change the video only while this run still owns it; tell whether it does."""
    result = await session.execute(
        update(Video)
        .where(Video.id == work.video_id, Video.claim_id == work.claim_id)
        .values(**values)
    )
    assert isinstance(result, CursorResult)  # noqa: S101 (narrows the type for mypy)
    return result.rowcount == 1


async def renew(session: AsyncSession, work: Work) -> bool:
    """Keep the claim; ``False`` means the video was deleted or taken over."""
    return await _update_claimed(session, work, claimed_until=datetime.now(UTC) + CLAIM)


async def save_result(
    session: AsyncSession,
    work: Work,
    *,
    duration_seconds: float,
    renditions: list[dict[str, object]],
    content_key: bytes,
    mark_key: bytes | None = None,
) -> bool:
    """Publish the finished stream."""
    return await _update_claimed(
        session,
        work,
        status="ready",
        error=None,
        claim_id=None,
        claimed_until=None,
        duration_seconds=duration_seconds,
        renditions=renditions,
        content_key=content_key,
        mark_key=mark_key,
        output_prefix=work.output_prefix,
    )


async def save_failure(session: AsyncSession, work: Work, error: str, *, final: bool) -> None:
    """Record why a run failed; unless ``final``, the video waits for another run."""
    video = await session.scalar(
        select(Video)
        .where(Video.id == work.video_id, Video.claim_id == work.claim_id)
        .with_for_update()
    )
    if video is None:
        return
    final = final or video.attempts >= MAX_ATTEMPTS
    video.status = "failed" if final else "uploaded"
    video.error = error if final else None
    video.claim_id = video.claimed_until = None


async def release(session: AsyncSession, work: Work) -> None:
    """Give the video back without counting the attempt (the process must stop)."""
    await _update_claimed(
        session,
        work,
        status="uploaded",
        claim_id=None,
        claimed_until=None,
        attempts=Video.attempts - 1,
    )
