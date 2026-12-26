"""The photo of a profile (#466): the same way as images in the community (#357).

The browser sends the file straight to private storage. The worker scans it, draws
a clean copy without position or camera data, and deletes the upload. Only the copy
is ever shown, through links that work for a few minutes.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import VirusScanner
from edurima.core.config import Settings
from edurima.core.errors import BadRequestError
from edurima.core.ids import new_id
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.instructors.models import InstructorProfile
from edurima.modules.media import service as media
from edurima.modules.media.images import CLEAN_TYPE, NotAnImageError, clean_image

log = get_logger(__name__)

PROCESS_JOB = "instructors.process_photo"
DELETE_JOB = "instructors.delete_files"
# Shown at most this large, on screens with many pixels too.
MAX_SIDE = 800


def folder(profile: InstructorProfile, photo_id: UUID | None = None) -> str:
    """Folder of one photo, or of all of them. Visitors see it: no account id in it."""
    home = f"tenants/{profile.tenant_id}/instructors/{profile.id}/"
    return f"{home}{photo_id}/" if photo_id else home


def source_key(profile: InstructorProfile, photo_id: UUID) -> str:
    """The upload as it came. Never shown."""
    return f"{folder(profile, photo_id)}source"


def clean_key(profile: InstructorProfile, photo_id: UUID) -> str:
    """The copy the worker made."""
    return f"{folder(profile, photo_id)}photo.webp"


async def delete_files(session: AsyncSession, prefix: str) -> None:
    """Queue the deletion now, and again once every upload address has expired."""
    now = datetime.now(UTC)
    for run_at in (now, now + timedelta(seconds=media.IMAGE_UPLOAD_TTL_SECONDS + 60)):
        await enqueue_job(
            session, DELETE_JOB, {"prefix": prefix}, tenant_id=current_tenant(), run_at=run_at
        )


async def drop_draft(session: AsyncSession, profile: InstructorProfile) -> None:
    """Forget the newest photo; its files stay only while visitors see them."""
    if profile.photo_id and profile.photo_id != profile.published_photo_id:
        await delete_files(session, folder(profile, profile.photo_id))
    profile.photo_id, profile.photo_status = None, "none"


async def start(
    session: AsyncSession,
    storage: ObjectStorage,
    settings: Settings,
    profile: InstructorProfile,
    *,
    content_type: str,
    size: int,
) -> media.UploadTicket:
    """Signed address for a new photo of exactly this type and size.

    Raises:
        BadRequestError: Not an image type we accept, or too large.
    """
    photo_id = new_id()
    ticket = media.create_image_upload(
        storage,
        settings,
        key=source_key(profile, photo_id),
        content_type=content_type,
        size=size,
    )
    await drop_draft(session, profile)
    profile.photo_id, profile.photo_status = photo_id, "uploading"
    return ticket


async def uploaded(
    session: AsyncSession, storage: ObjectStorage, settings: Settings, profile: InstructorProfile
) -> None:
    """The browser has sent the file: queue the check. Repeating it changes nothing.

    Raises:
        BadRequestError: ``image_missing``: nothing arrived.
    """
    if profile.photo_id is None or profile.photo_status == "uploading":
        info = (
            await storage.head(source_key(profile, profile.photo_id)) if profile.photo_id else None
        )
        if info is None or info.size > settings.community_image_max_bytes:
            raise BadRequestError("The photo is missing. Upload it again.", reason="image_missing")
        profile.photo_status = "processing"
        await enqueue_job(
            session,
            PROCESS_JOB,
            {"profile_id": str(profile.id), "photo_id": str(profile.photo_id)},
            tenant_id=profile.tenant_id,
            dedupe_key=f"instructor-photo:{profile.photo_id}",
        )


async def process(
    session: AsyncSession,
    storage: ObjectStorage,
    scanner: VirusScanner,
    settings: Settings,
    profile_id: UUID,
    photo_id: UUID,
) -> None:
    """Scan one upload and make its clean copy; the upload itself is always deleted.

    Raises:
        ScannerUnavailableError: No verdict; the job is retried and nobody sees it meanwhile.
    """
    profile = await session.scalar(
        select(InstructorProfile)
        .where(
            InstructorProfile.tenant_id == current_tenant(),
            InstructorProfile.id == profile_id,
            InstructorProfile.photo_id == photo_id,
            InstructorProfile.photo_status == "processing",
        )
        .with_for_update()
    )
    # Replaced or deleted since; whoever did that deletes the files.
    if profile is None:
        return
    source = source_key(profile, photo_id)
    stored = await storage.read(source, max_bytes=settings.community_image_max_bytes)
    profile.photo_status = "rejected"
    if stored is not None and media.image_type(stored.data) is not None:
        malware = await scanner.scan(stored.data)
        if malware:
            log.warning("instructor_photo_infected", profile_id=str(profile.id), malware=malware)
        else:
            try:
                # Decoding takes long: keep the event loop free.
                clean = await asyncio.to_thread(clean_image, stored.data, max_side=MAX_SIDE)
            except NotAnImageError as exc:
                log.info("instructor_photo_refused", profile_id=str(profile.id), why=str(exc))
            else:
                await storage.write(
                    clean_key(profile, photo_id), clean.data, content_type=CLEAN_TYPE
                )
                # A new photo is a change: an admin looks at it before it shows.
                profile.photo_status, profile.waiting = "ready", True
    await delete_files(session, source)
