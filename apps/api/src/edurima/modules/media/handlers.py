"""Background work of ``media``: deleting files of videos (#13)."""

from functools import lru_cache
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler, periodic_task
from edurima.core.storage import ObjectStorage, create_storage
from edurima.modules.media.videos import DELETE_JOB, drop_abandoned_uploads


@lru_cache
def get_storage() -> ObjectStorage:
    """The worker's storage client, built on first use (tests replace it)."""
    return create_storage(get_settings())


@job_handler(DELETE_JOB)
async def delete_video_files(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Delete a video's folder: source, playlists, segments and poster."""
    await get_storage().delete_prefix(payload["prefix"])


@periodic_task("media.drop_abandoned_uploads", every_seconds=3600)
async def drop_abandoned(session: AsyncSession) -> int:
    """Drop uploads that nobody finished."""
    return await drop_abandoned_uploads(session, get_storage(), get_settings())
