"""Public service of the media module: private files and signed URLs (#163, #152, #15).

Other modules call these functions; they never talk to storage directly.

Access rights and technical tokens are separate (``docs/architecture/security.md``):
the caller decides *who* may watch (enrollment). This module only issues
short-lived URLs. Their lifetime is never tied to the video length: the player
asks for a fresh one in the background, so pausing overnight and resuming
works, while a URL copied out of the player stops working within minutes.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError
from edurima.core.ids import new_id
from edurima.core.storage import ObjectStorage

# MP4 (H.264/AAC) plays in every browser without a streaming server.
RECORDING_CONTENT_TYPE = "video/mp4"
# Payment screenshots: images a browser shows by itself, recognised by their
# first bytes. SVG is not allowed (it can carry scripts).
PROOF_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
_PROOF_UPLOAD_TTL_SECONDS = 600
IMAGE_UPLOAD_TTL_SECONDS = 600
# Ask for a new URL once this share of its lifetime has passed.
_RENEW_AT = 0.6


@dataclass(frozen=True)
class UploadTicket:
    """Where and how the admin's browser uploads one recording."""

    key: str
    url: str
    # Headers the PUT must carry (the content type is part of the signature).
    headers: dict[str, str]
    expires_at: datetime


@dataclass(frozen=True)
class PlaybackTicket:
    """A short-lived URL to stream one recording."""

    url: str
    expires_at: datetime
    # When the player should fetch the next URL (before this one expires).
    renew_after: datetime


def _recording_prefix(tenant_id: UUID, session_id: UUID) -> str:
    """Keys are grouped by tenant, so one tenant's files can be listed, moved or erased."""
    return f"tenants/{tenant_id}/recordings/{session_id}/"


def create_recording_upload(
    storage: ObjectStorage, settings: Settings, *, tenant_id: UUID, session_id: UUID
) -> UploadTicket:
    """Presign the upload of a new recording for one lecture.

    Every upload gets a fresh, unguessable key, so replacing a recording never
    overwrites a file a student may be watching.
    """
    key = f"{_recording_prefix(tenant_id, session_id)}{new_id()}.mp4"
    ttl = settings.recording_upload_ttl_seconds
    url = storage.presign_put(key, content_type=RECORDING_CONTENT_TYPE, expires_in=ttl)
    return UploadTicket(
        key=key,
        url=url,
        headers={"Content-Type": RECORDING_CONTENT_TYPE},
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
    )


async def verify_recording_upload(
    storage: ObjectStorage,
    settings: Settings,
    *,
    tenant_id: UUID,
    session_id: UUID,
    key: str,
) -> None:
    """Check an uploaded recording before a lecture points to it.

    Raises:
        BadRequestError: The key belongs to another lecture or tenant, the file
            is missing, is not MP4, or is too large (then it is deleted).
    """
    # Only keys issued for this lecture: an admin can't attach someone else's file.
    if not key.startswith(_recording_prefix(tenant_id, session_id)) or ".." in key:
        raise BadRequestError("This upload does not belong to this lecture.")
    info = await storage.head(key)
    if info is None:
        raise BadRequestError("The upload is not finished. Try again when it completes.")
    # The signed PUT fixes the content type; size can only be checked afterwards.
    if info.content_type != RECORDING_CONTENT_TYPE or info.size > settings.recording_max_bytes:
        await storage.delete(key)
        raise BadRequestError("Recordings must be MP4 files within the size limit.")


def playback_ticket(storage: ObjectStorage, settings: Settings, key: str) -> PlaybackTicket:
    """Issue a short-lived streaming URL (the caller has checked access)."""
    ttl = settings.media_url_ttl_seconds
    now = datetime.now(UTC)
    return PlaybackTicket(
        url=storage.presign_get(key, expires_in=ttl),
        expires_at=now + timedelta(seconds=ttl),
        renew_after=now + timedelta(seconds=int(ttl * _RENEW_AT)),
    )


async def delete_recording(storage: ObjectStorage, key: str) -> None:
    """Remove a recording file from storage."""
    await storage.delete(key)


# --- Payment proofs (#152) ------------------------------------------------------------
def _proof_prefix(tenant_id: UUID, order_id: UUID) -> str:
    """Folder of one order's uploads."""
    return f"tenants/{tenant_id}/payment-proofs/{order_id}/"


def image_type(data: bytes) -> str | None:
    """The image type the first bytes prove, or ``None`` for anything else."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _check_proof(settings: Settings, content_type: str, size: int) -> None:
    """Raise BadRequestError unless this type and size may be uploaded."""
    if content_type not in PROOF_EXTENSIONS or not 0 < size <= settings.payment_proof_max_bytes:
        raise BadRequestError("Upload a JPEG, PNG or WebP image within the size limit.")


def create_proof_upload(
    storage: ObjectStorage,
    settings: Settings,
    *,
    tenant_id: UUID,
    order_id: UUID,
    content_type: str,
    size: int,
) -> UploadTicket:
    """Presign the upload of one screenshot; type and exact size are part of the signature."""
    _check_proof(settings, content_type, size)
    key = f"{_proof_prefix(tenant_id, order_id)}{new_id()}.{PROOF_EXTENSIONS[content_type]}"
    ttl = _PROOF_UPLOAD_TTL_SECONDS
    return UploadTicket(
        key=key,
        url=storage.presign_put(key, content_type=content_type, expires_in=ttl, size=size),
        # The browser adds Content-Length itself; scripts may not set it.
        headers={"Content-Type": content_type},
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
    )


async def verify_proof_upload(
    storage: ObjectStorage, settings: Settings, *, tenant_id: UUID, order_id: UUID, key: str
) -> None:
    """Check that ``key`` is a finished, acceptable upload for this order."""
    if not key.startswith(_proof_prefix(tenant_id, order_id)) or ".." in key:
        raise BadRequestError("This upload does not belong to this order.")
    info = await storage.head(key)
    if info is None:
        raise BadRequestError("The upload is not finished. Try again when it completes.")
    try:
        _check_proof(settings, info.content_type, info.size)
    except BadRequestError:
        await storage.delete(key)
        raise


# --- Community images (#357) -------------------------------------------------------------
def member_images_prefix(tenant_id: UUID, user_id: UUID) -> str:
    """Folder of everything one member uploaded to the community."""
    return f"tenants/{tenant_id}/community/{user_id}/"


def create_image_upload(
    storage: ObjectStorage, settings: Settings, *, key: str, content_type: str, size: int
) -> UploadTicket:
    """Presign the upload of one image; type and exact size are part of the signature."""
    if content_type not in PROOF_EXTENSIONS:
        raise BadRequestError("Upload a JPEG, PNG or WebP image.", reason="image_type")
    if not 0 < size <= settings.community_image_max_bytes:
        raise BadRequestError("The image is too large.", reason="image_size")
    ttl = IMAGE_UPLOAD_TTL_SECONDS
    return UploadTicket(
        key=key,
        url=storage.presign_put(key, content_type=content_type, expires_in=ttl, size=size),
        headers={"Content-Type": content_type},
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
    )


def image_url(storage: ObjectStorage, settings: Settings, key: str) -> str:
    """Signed address that shows the image for a few minutes (the caller checked access)."""
    return storage.presign_get(key, expires_in=settings.media_url_ttl_seconds)


# --- Files of lessons (#15), live lectures (#424) and projects (#385) -------------------
# Slides, documents, code and manifests. Always stored and served as a plain
# download, so a browser never opens one as a page.
ATTACHMENT_EXTENSIONS = frozenset(
    {
        "pdf",
        "zip",
        "pptx",
        "docx",
        "xlsx",
        "txt",
        "md",
        "yaml",
        "yml",
        "json",
        "png",
        "jpg",
        "drawio",
    }
)
_ATTACHMENT_TYPE = "application/octet-stream"
_ATTACHMENT_UPLOAD_TTL_SECONDS = 1800


def lesson_prefix(tenant_id: UUID, lesson_id: UUID) -> str:
    """Folder of one lesson's attachments."""
    return f"tenants/{tenant_id}/lessons/{lesson_id}/"


def lecture_prefix(tenant_id: UUID, session_id: UUID) -> str:
    """Folder of the files of one live lecture (#424); its recording is elsewhere."""
    return f"tenants/{tenant_id}/lectures/{session_id}/"


def project_prefix(tenant_id: UUID, project_id: UUID) -> str:
    """Folder of the files of one project with an organisation (#385)."""
    return f"tenants/{tenant_id}/projects/{project_id}/"


def homework_prefix(tenant_id: UUID, user_id: UUID) -> str:
    """Folder of every file one student handed in with homework (#456)."""
    return f"tenants/{tenant_id}/homework/{user_id}/"


def create_attachment_upload(
    storage: ObjectStorage,
    settings: Settings,
    *,
    prefix: str,
    name: str,
    size: int,
    max_bytes: int | None = None,
) -> UploadTicket:
    """Presign the upload of one file into ``prefix``; the exact size is in the signature.

    ``max_bytes`` is for files with a smaller limit than ``ATTACHMENT_MAX_BYTES``.
    """
    if name.rpartition(".")[2].lower() not in ATTACHMENT_EXTENSIONS:
        raise BadRequestError("This file type is not allowed.", reason="attachment_type")
    if not 0 < size <= (max_bytes or settings.attachment_max_bytes):
        raise BadRequestError("The file is too large.", reason="attachment_size")
    key = f"{prefix}{new_id()}"
    ttl = _ATTACHMENT_UPLOAD_TTL_SECONDS
    return UploadTicket(
        key=key,
        url=storage.presign_put(key, content_type=_ATTACHMENT_TYPE, expires_in=ttl, size=size),
        headers={"Content-Type": _ATTACHMENT_TYPE},
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
    )


async def verify_attachment_upload(
    storage: ObjectStorage,
    settings: Settings,
    *,
    prefix: str,
    key: str,
    max_bytes: int | None = None,
) -> int:
    """Check that ``key`` is a finished upload in ``prefix``; return its size."""
    if not key.startswith(prefix) or ".." in key:
        raise BadRequestError("This upload does not belong here.")
    info = await storage.head(key)
    if info is None or info.size > (max_bytes or settings.attachment_max_bytes):
        raise BadRequestError("The upload is not finished. Try again when it completes.")
    return info.size


def attachment_url(storage: ObjectStorage, settings: Settings, key: str, name: str) -> str:
    """Signed address that downloads the file under its own name."""
    return storage.presign_get(key, expires_in=settings.media_url_ttl_seconds, filename=name)
