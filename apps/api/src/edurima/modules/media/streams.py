"""Playing a finished video (#14): playlists with signed segments, and the key.

The caller decides who may watch, on every request. What leaves this module:

- the master playlist, which only lists the qualities;
- one playlist per quality, whose segment addresses are signed for minutes. The
  player asks for the playlist again before they expire;
- the 16-byte key. Without it the segments are noise.

So a copied playlist stops working within minutes, and nothing in the bucket is
readable by itself.
"""

import asyncio
from dataclasses import dataclass
from uuid import UUID

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import NotFoundError
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.media.models import Video
from edurima.modules.media.transcoding import KEY_URI, PLAYLIST, POSTER
from edurima.modules.media.watermark import A_NAME, B_NAME, variants

PLAYLIST_TYPE = "application/vnd.apple.mpegurl"
# Twelve hours of segments fit easily.
_MAX_PLAYLIST_BYTES = 2 * 1024**2
# Tells our player, in seconds, when to ask for the playlist again. Other players
# skip tags they don't know.
RENEW_TAG = "#EXT-X-EDURIMA-RENEW"
# Ask again once this share of the addresses' lifetime has passed.
_RENEW_AT = 0.6
# Personal answers: no cache may keep them.
_PRIVATE = {"Cache-Control": "private, no-store"}


@dataclass(frozen=True)
class VideoSummary:
    """What other modules show about a video."""

    id: UUID
    title: str
    status: str
    duration_seconds: float | None


async def get_summaries(session: AsyncSession, ids: set[UUID]) -> dict[UUID, VideoSummary]:
    """Videos of the current tenant by id (one query)."""
    if not ids:
        return {}
    rows = await session.scalars(
        select(Video).where(Video.tenant_id == current_tenant(), Video.id.in_(ids))
    )
    return {v.id: VideoSummary(v.id, v.title, v.status, v.duration_seconds) for v in rows}


async def get_playable(session: AsyncSession, video_id: UUID | None) -> Video:
    """The video, if it is ready to stream."""
    query = select(Video).where(Video.tenant_id == current_tenant(), Video.id == video_id)
    video = None if video_id is None else await session.scalar(query)
    if video is None or video.status != "ready":
        raise NotFoundError("This video is not ready.")
    return video


def poster_url(storage: ObjectStorage, settings: Settings, video: Video) -> str:
    """Signed address of the poster image."""
    return storage.presign_get(
        f"{video.output_prefix}{POSTER}", expires_in=settings.media_url_ttl_seconds
    )


def _master(video: Video) -> str:
    """The list of qualities, best first; the addresses are relative to this one."""
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-INDEPENDENT-SEGMENTS"]
    for r in reversed(video.renditions or []):
        size = f"{r['width']}x{r['height']}"
        lines.append(f"#EXT-X-STREAM-INF:BANDWIDTH={r['bandwidth']},RESOLUTION={size}")
        lines.append(f"{r['name']}.m3u8")
    return "\n".join(lines) + "\n"


def personal(video: Video, stored: str, viewer: UUID) -> str:
    """The playlist with this viewer's own mix of the two versions (#165)."""
    if video.mark_key is None:
        return stored
    lines = stored.splitlines()
    places = [i for i, line in enumerate(lines) if line and not line.startswith("#")]
    mix = variants(video.mark_key, viewer, len(places))
    for i, other in zip(places, mix, strict=True):
        if other:
            lines[i] = lines[i].replace(A_NAME, B_NAME)
    return "\n".join(lines)


def _sign(storage: ObjectStorage, folder: str, stored: str, expires_in: int) -> str:
    """Give the stored playlist real addresses: signed segments and the key's path."""
    lines = []
    for line in stored.splitlines():
        if line == "#EXT-X-ENDLIST":
            lines.append(f"{RENEW_TAG}:{int(expires_in * _RENEW_AT)}")
        if line and not line.startswith("#"):
            line = storage.presign_get(folder + line, expires_in=expires_in)
        lines.append(line.replace(KEY_URI, "key"))
    return "\n".join(lines) + "\n"


async def playlist_response(
    storage: ObjectStorage, settings: Settings, video: Video, name: str, *, viewer: UUID
) -> Response:
    """``master`` or the playlist of one quality; the caller has checked ``viewer``'s access."""
    if video.status != "ready":
        raise NotFoundError("This video is not ready.")
    if name == "master":
        return Response(_master(video), media_type=PLAYLIST_TYPE, headers=_PRIVATE)
    # Only names this video has: the value becomes part of an object key.
    if name not in {r["name"] for r in video.renditions or []}:
        raise NotFoundError("Unknown quality.")
    folder = f"{video.output_prefix}{name}/"
    stored = await storage.read(folder + PLAYLIST, max_bytes=_MAX_PLAYLIST_BYTES)
    if stored is None:
        raise NotFoundError("This video is not ready.")
    # Signing a long lesson is hundreds of small computations: not on the event loop.
    text = await asyncio.to_thread(
        _sign,
        storage,
        folder,
        personal(video, stored.data.decode(), viewer),
        settings.media_url_ttl_seconds,
    )
    return Response(text, media_type=PLAYLIST_TYPE, headers=_PRIVATE)


def key_response(video: Video) -> Response:
    """The key of the segments; the caller has checked access."""
    if video.status != "ready" or video.content_key is None:
        raise NotFoundError("This video is not ready.")
    return Response(video.content_key, media_type="application/octet-stream", headers=_PRIVATE)
