"""Files students hand in with homework (#456).

1. ``start_upload`` signs an address; the browser sends the file to private storage.
2. ``add`` attaches the upload as ``scanning`` and queues a job.
3. ``scan`` (worker) looks for malware. Only a clean file can be opened.

An upload address keeps working for a few minutes, so a file could be replaced
after the scan. The scan records the ETag, and ``download_url`` refuses a file
whose ETag has changed (the same as payment proofs, #152).
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import VirusScanner
from edurima.core.config import Settings
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.homework.models import Homework, HomeworkFile
from edurima.modules.media import service as media

log = get_logger(__name__)

SCAN_JOB = "homework.scan_file"
DELETE_JOB = "homework.delete_files"
MAX_FILES = 5
# The scanner takes 10 MiB at most (infra/k8s/platform/clamav).
MAX_BYTES = 10_000_000


async def files_of(
    session: AsyncSession, homework_id: UUID, user_ids: Sequence[UUID]
) -> list[HomeworkFile]:
    """The files of some students for one homework, oldest first."""
    rows = await session.scalars(
        select(HomeworkFile)
        .where(
            HomeworkFile.tenant_id == current_tenant(),
            HomeworkFile.homework_id == homework_id,
            HomeworkFile.user_id.in_(user_ids),
        )
        .order_by(HomeworkFile.id)
    )
    return list(rows)


async def get_file(session: AsyncSession, file_id: UUID) -> HomeworkFile:
    """One file of the current tenant (the caller checks whose it is)."""
    row = await session.scalar(
        select(HomeworkFile).where(
            HomeworkFile.tenant_id == current_tenant(), HomeworkFile.id == file_id
        )
    )
    if row is None:
        raise NotFoundError("File not found.")
    return row


def _prefix(homework: Homework, user_id: UUID) -> str:
    """Where this student's files for this homework go."""
    return f"{media.homework_prefix(homework.tenant_id, user_id)}{homework.id}/"


def start_upload(
    storage: ObjectStorage,
    settings: Settings,
    homework: Homework,
    user_id: UUID,
    *,
    name: str,
    size: int,
) -> media.UploadTicket:
    """Sign the upload of one file of exactly this size."""
    return media.create_attachment_upload(
        storage,
        settings,
        prefix=_prefix(homework, user_id),
        name=name,
        size=size,
        max_bytes=MAX_BYTES,
    )


async def add(
    session: AsyncSession,
    storage: ObjectStorage,
    settings: Settings,
    homework: Homework,
    user_id: UUID,
    *,
    name: str,
    key: str,
) -> None:
    """Attach a finished upload and queue its scan; the same upload twice is one file.

    The caller asked ``service.ensure_open``, which lets one change in at a time.

    Raises:
        ConflictError: ``too_many_attachments``.
    """
    own = await files_of(session, homework.id, [user_id])
    if any(f.key == key for f in own):
        return
    if len(own) >= MAX_FILES:
        raise ConflictError("Too many files.", reason="too_many_attachments")
    folder = _prefix(homework, user_id)
    size = await media.verify_attachment_upload(
        storage, settings, prefix=folder, max_bytes=MAX_BYTES, key=key
    )
    row = HomeworkFile(
        tenant_id=homework.tenant_id,
        homework_id=homework.id,
        user_id=user_id,
        name=name,
        key=key,
        bytes=size,
        status="scanning",
    )
    session.add(row)
    await session.flush()
    await enqueue_job(
        session,
        SCAN_JOB,
        {"file_id": str(row.id)},
        tenant_id=homework.tenant_id,
        dedupe_key=f"homework-scan:{row.id}",
    )


async def remove(session: AsyncSession, row: HomeworkFile) -> None:
    """Take a file off; a job deletes it from storage once this is saved."""
    await session.delete(row)
    await session.flush()
    await delete_later(session, row.key)


async def delete_later(session: AsyncSession, prefix: str) -> None:
    """Queue the deletion of everything under ``prefix`` (retried while storage is down)."""
    await enqueue_job(
        session,
        DELETE_JOB,
        {"prefix": prefix},
        tenant_id=current_tenant(),
        # The last id of the path: the file's own, or the student's for their whole folder.
        dedupe_key=f"homework-delete:{prefix.rstrip('/').rpartition('/')[2]}",
    )


async def scan(
    session: AsyncSession, storage: ObjectStorage, scanner: VirusScanner, file_id: UUID
) -> None:
    """Scan one file and record the verdict; a bad file is deleted.

    Raises:
        ScannerUnavailableError: No verdict; the job is retried, and the file
            can't be opened meanwhile.
    """
    row = await session.scalar(
        select(HomeworkFile).where(
            HomeworkFile.tenant_id == current_tenant(), HomeworkFile.id == file_id
        )
    )
    # Taken off since: nothing to scan.
    if row is None or row.status != "scanning":
        return
    stored = await storage.read(row.key, max_bytes=MAX_BYTES)
    malware = await scanner.scan(stored.data) if stored else None
    if stored is None or malware:
        log.warning("homework_file_refused", file_id=str(file_id), malware=malware)
        row.status = "refused"
        await storage.delete(row.key)
        return
    row.status, row.etag = "clean", stored.etag


async def download_url(storage: ObjectStorage, settings: Settings, row: HomeworkFile) -> str:
    """A short-lived address that downloads a clean file under its own name.

    Raises:
        ConflictError: ``scanning``, ``refused``, or ``changed`` since the scan.
    """
    if row.status == "refused":
        raise ConflictError("This file was refused.", reason="refused")
    if row.status != "clean":
        raise ConflictError("This file has not been scanned yet.", reason="scanning")
    info = await storage.head(row.key)
    if info is None or info.etag != row.etag:
        log.warning("homework_file_changed_after_scan", file_id=str(row.id))
        raise ConflictError("This file changed after it was scanned.", reason="changed")
    return media.attachment_url(storage, settings, row.key, row.name)
