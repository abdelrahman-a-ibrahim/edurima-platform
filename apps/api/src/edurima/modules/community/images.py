"""Images in posts (#357).

1. ``start_upload`` gives the browser a signed URL; the file goes straight to
   private storage.
2. ``set_images`` puts the uploads on a post and queues a job for each.
3. ``process`` (worker) scans the file and draws a clean copy without GPS or
   camera data. Only that copy is shown, through short-lived links. The browser
   never gets a URL that can write to it, so it can't be swapped afterwards.
"""

import asyncio
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import VirusScanner
from edurima.core.config import Settings
from edurima.core.errors import BadRequestError
from edurima.core.ids import new_id
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.community.access import Member
from edurima.modules.community.models import CommunityImage, CommunityPost
from edurima.modules.media import service as media
from edurima.modules.media.images import CLEAN_TYPE, NotAnImageError, clean_image

log = get_logger(__name__)

PROCESS_JOB = "community.process_image"
DELETE_JOB = "community.delete_files"
MAX_IMAGES = 4
# Uploads that never reached a post, and images dropped from one, stay this long.
UNUSED_FOR = timedelta(days=1)


@dataclass(frozen=True)
class ImageRef:
    """An uploaded image as the author placed it on the post."""

    id: UUID
    alt: str = ""


def _folder(image: CommunityImage) -> str:
    """Folder of one image: the upload and the clean copy."""
    return f"{media.member_images_prefix(image.tenant_id, image.author_id)}{image.id}/"


def source_key(image: CommunityImage) -> str:
    """The upload as it came, with whatever is in it. Never shown."""
    return f"{_folder(image)}source"


def clean_key(image: CommunityImage) -> str:
    """The copy the worker made."""
    return f"{_folder(image)}image.webp"


async def _delete_files(session: AsyncSession, prefix: str) -> None:
    """Queue the deletion of files: once this commits, and once upload URLs have expired.

    The second run catches a file sent with a URL that was still valid.
    """
    now = datetime.now(UTC)
    for run_at in (now, now + timedelta(seconds=media.IMAGE_UPLOAD_TTL_SECONDS + 60)):
        await enqueue_job(
            session, DELETE_JOB, {"prefix": prefix}, tenant_id=current_tenant(), run_at=run_at
        )


async def start_upload(
    session: AsyncSession,
    storage: ObjectStorage,
    settings: Settings,
    member: Member,
    *,
    content_type: str,
    size: int,
) -> tuple[CommunityImage, media.UploadTicket]:
    """Signed URL for one image of exactly this type and size.

    Raises:
        BadRequestError: Not an image type we accept, or too large.
    """
    image = CommunityImage(id=new_id(), tenant_id=current_tenant(), author_id=member.user_id)
    ticket = media.create_image_upload(
        storage, settings, key=source_key(image), content_type=content_type, size=size
    )
    session.add(image)
    await session.flush()
    return image, ticket


async def set_images(
    session: AsyncSession,
    storage: ObjectStorage,
    settings: Settings,
    post: CommunityPost,
    refs: Sequence[ImageRef],
) -> None:
    """Make ``refs`` the images of the author's post, in this order.

    Images already on the post stay as they are; new ones are queued for
    processing; the others leave the post and are deleted within a day.

    Raises:
        BadRequestError: Too many, repeated, or not a finished upload of the author.
    """
    wanted = {ref.id: ref for ref in refs}
    if len(refs) > MAX_IMAGES or len(wanted) < len(refs):
        raise BadRequestError("Too many images.", reason="too_many_images")
    rows = await session.scalars(
        select(CommunityImage)
        .where(
            CommunityImage.tenant_id == current_tenant(),
            # Only the author's own uploads, never someone else's image.
            CommunityImage.author_id == post.author_id,
            (CommunityImage.post_id == post.id) | CommunityImage.id.in_(wanted),
        )
        .with_for_update()
    )
    found = {image.id: image for image in rows}

    # Images the author took off the post.
    for image in found.values():
        if image.id not in wanted:
            image.post_id = None

    for position, ref in enumerate(refs):
        placed = found.get(ref.id)
        if placed is None or (placed.post_id != post.id and placed.status != "uploading"):
            raise BadRequestError("An image is missing. Upload it again.", reason="image_missing")
        placed.position, placed.alt = position, ref.alt
        if placed.post_id == post.id:
            continue
        info = await storage.head(source_key(placed))
        if info is None or info.size > settings.community_image_max_bytes:
            raise BadRequestError("An image is missing. Upload it again.", reason="image_missing")
        placed.post_id, placed.status = post.id, "processing"
        await enqueue_job(
            session,
            PROCESS_JOB,
            {"image_id": str(placed.id)},
            tenant_id=placed.tenant_id,
            dedupe_key=f"community-image:{placed.id}",
        )


async def process(
    session: AsyncSession,
    storage: ObjectStorage,
    scanner: VirusScanner,
    settings: Settings,
    image_id: UUID,
) -> None:
    """Scan one upload and make its clean copy; the upload itself is always deleted.

    Raises:
        ScannerUnavailableError: No verdict; the job is retried and nobody sees
            the image meanwhile.
    """
    image = await session.scalar(
        select(CommunityImage)
        .where(
            CommunityImage.tenant_id == current_tenant(),
            CommunityImage.id == image_id,
            CommunityImage.status == "processing",
        )
        .with_for_update()
    )
    # Deleted with its author's account since.
    if image is None:
        return
    stored = await storage.read(source_key(image), max_bytes=settings.community_image_max_bytes)
    image.status = "rejected"
    if stored is not None and media.image_type(stored.data) is not None:
        malware = await scanner.scan(stored.data)
        if malware:
            log.warning("community_image_infected", image_id=str(image.id), malware=malware)
        else:
            try:
                # Decoding takes long: keep the event loop free.
                clean = await asyncio.to_thread(clean_image, stored.data)
            except NotAnImageError as exc:
                log.info("community_image_refused", image_id=str(image.id), why=str(exc))
            else:
                await storage.write(clean_key(image), clean.data, content_type=CLEAN_TYPE)
                image.status = "ready"
                image.width, image.height = clean.width, clean.height
    await _delete_files(session, source_key(image))


async def of_posts(
    session: AsyncSession, post_ids: Collection[UUID]
) -> dict[UUID, list[CommunityImage]]:
    """The images of these posts, in order. The caller has checked access to the posts."""
    found: dict[UUID, list[CommunityImage]] = defaultdict(list)
    if post_ids:
        rows = await session.scalars(
            select(CommunityImage)
            .where(
                CommunityImage.tenant_id == current_tenant(), CommunityImage.post_id.in_(post_ids)
            )
            .order_by(CommunityImage.position, CommunityImage.id)
        )
        for image in rows:
            if image.post_id is not None:
                found[image.post_id].append(image)
    return found


async def drop_unused(session: AsyncSession, *, limit: int = 200) -> int:
    """Delete images that belong to no post for a day; returns how many."""
    rows = await session.scalars(
        select(CommunityImage)
        .where(
            CommunityImage.tenant_id == current_tenant(),
            CommunityImage.post_id.is_(None),
            CommunityImage.updated_at < datetime.now(UTC) - UNUSED_FOR,
        )
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    unused = list(rows)
    for image in unused:
        await _delete_files(session, _folder(image))
        await session.delete(image)
    return len(unused)


async def forget_member(session: AsyncSession, user_id: UUID) -> None:
    """Delete every image of one member (account deletion)."""
    tenant = current_tenant()
    await session.execute(
        delete(CommunityImage).where(
            CommunityImage.tenant_id == tenant, CommunityImage.author_id == user_id
        )
    )
    await _delete_files(session, media.member_images_prefix(tenant, user_id))
