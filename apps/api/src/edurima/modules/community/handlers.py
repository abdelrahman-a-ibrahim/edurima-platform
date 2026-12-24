"""Background work of ``community``: images (#357)."""

from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import create_scanner
from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler, periodic_task
from edurima.core.storage import ObjectStorage, create_storage
from edurima.modules.community import images


@lru_cache
def get_storage() -> ObjectStorage:
    """The worker's storage client, built on first use (tests replace it)."""
    return create_storage(get_settings())


@job_handler(images.PROCESS_JOB)
async def process_image(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Scan an upload and make its clean copy (retried while the scanner is unavailable)."""
    settings = get_settings()
    await images.process(
        ctx.session, get_storage(), create_scanner(settings), settings, UUID(payload["image_id"])
    )


@job_handler(images.DELETE_JOB)
async def delete_files(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Delete files that are no longer needed."""
    await get_storage().delete_prefix(payload["prefix"])


@periodic_task("community.drop_unused_images", every_seconds=3600)
async def drop_unused_images(session: AsyncSession) -> int:
    """Delete uploads that never reached a post, and images dropped from one."""
    return await images.drop_unused(session)
