"""Background work of ``instructors``: photos (#466), and old applications (#476)."""

from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import create_scanner
from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler, periodic_task
from edurima.core.storage import ObjectStorage, create_storage
from edurima.modules.instructors import joining, photos


@lru_cache
def get_storage() -> ObjectStorage:
    """The worker's storage client, built on first use (tests replace it)."""
    return create_storage(get_settings())


@job_handler(photos.PROCESS_JOB)
async def process_photo(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Scan an upload and make its clean copy (retried while the scanner is unavailable)."""
    settings = get_settings()
    await photos.process(
        ctx.session,
        get_storage(),
        create_scanner(settings),
        settings,
        UUID(payload["profile_id"]),
        UUID(payload["photo_id"]),
    )


@job_handler(photos.DELETE_JOB)
async def delete_files(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Delete files that are no longer needed."""
    await get_storage().delete_prefix(payload["prefix"])


@periodic_task("instructors.purge_joining", every_seconds=3600)
async def purge_joining(session: AsyncSession) -> int:
    """Delete expired invitations, and applications that were settled long ago."""
    return await joining.purge(session)
