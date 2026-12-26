"""Background work of ``homework`` (#456): scans, deletions, the daily reminder."""

from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import create_scanner
from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler, periodic_task
from edurima.core.storage import ObjectStorage, create_storage
from edurima.modules.homework import files, waiting


@lru_cache
def get_storage() -> ObjectStorage:
    """The worker's storage client, built on first use (tests replace it)."""
    return create_storage(get_settings())


@job_handler(files.SCAN_JOB)
async def scan_file(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Scan one file (retried while the scanner is unavailable)."""
    scanner = create_scanner(get_settings())
    await files.scan(ctx.session, get_storage(), scanner, UUID(payload["file_id"]))


@job_handler(files.DELETE_JOB)
async def delete_files(_: JobContext, payload: dict[str, Any]) -> None:
    """Delete files that are no longer needed."""
    await get_storage().delete_prefix(payload["prefix"])


@periodic_task("homework.waiting", every_seconds=900)
async def remind_instructors(session: AsyncSession) -> int:
    """Each morning, tell instructors which groups have work to answer."""
    return await waiting.remind(session)
