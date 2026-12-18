"""Public service of the media module: private recordings and signed URLs (#163).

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
