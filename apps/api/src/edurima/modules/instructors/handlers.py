"""Background work of ``instructors`` (#466): photos."""

from functools import lru_cache
from typing import Any
from uuid import UUID

from edurima.core.antivirus import create_scanner
from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler
from edurima.core.storage import ObjectStorage, create_storage
from edurima.modules.instructors import photos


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
