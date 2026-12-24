"""Finds the account behind a leaked recording (#165).

``python -m edurima.trace VIDEO_ID leaked.mp4`` compares the copy with the
original upload, reads the hidden sequence and scores every account of the
academy. It needs ffmpeg, so run it in the ``transcoder`` image. The runbook
``docs/runbooks/leaked-recording.md`` says when a result may be trusted.

It only reads: nothing is stored and nobody is blocked.
"""

import argparse
import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.db.session import create_database
from edurima.core.storage import create_storage
from edurima.core.tenancy import all_tenants, reset_current_tenant, set_current_tenant
from edurima.models import import_all_models
from edurima.modules.auth.service import get_user_contacts, list_user_ids
from edurima.modules.media.transcoding import SEGMENT_SECONDS, run_tool
from edurima.modules.media.videos import find_marked
from edurima.modules.media.watermark import (
    GRID_HEIGHT,
    GRID_WIDTH,
    STEPS,
    Frames,
    chance,
    find_start,
    read_marks,
    score,
)

# Name an account only when chance alone would do this less than once in 10,000.
CERTAIN = 1e-4
# A leaked file can come from anywhere: only plain video files, no playlists.
_FORMATS = "mov,mp4,matroska,webm,mpegts,avi"


@dataclass(frozen=True)
class Suspect:
    """One account and how well its sequence fits."""

    user_id: UUID
    score: float
    # Probability of a score this high if nobody of the academy leaked the copy.
    chance: float


async def read_frames(path: Path, corners: str | None = None) -> Frames:
    """The video as tiny grey pictures, two a second.

    ``corners`` are the four corners of the screen in a video filmed with a phone:
    top left, top right, bottom left, bottom right, as ``x,y`` in pixels.
    """
    straighten = ""
    if corners:
        points = [int(n) for pair in corners.split() for n in pair.split(",")]
        if len(points) != 8:
            raise ValueError("corners: four points, for example '90,60 1190,80 100,650 1200,640'")
        names = ("x0", "y0", "x1", "y1", "x2", "y2", "x3", "y3")
        where = ":".join(f"{n}={v}" for n, v in zip(names, points, strict=True))
        straighten = f"perspective={where}:sense=source,"
    raw = await run_tool(
        *("ffmpeg", "-nostdin", "-loglevel", "error"),
        *("-protocol_whitelist", "file,pipe", "-format_whitelist", _FORMATS, "-i", str(path)),
        *("-map", "0:v:0", "-vf"),
        f"{straighten}fps={STEPS}/{SEGMENT_SECONDS}:start_time=0,"
        f"scale={GRID_WIDTH}:{GRID_HEIGHT}:flags=area,format=gray",
        *("-f", "rawvideo", "pipe:1"),
    )
    size = GRID_WIDTH * GRID_HEIGHT
    return [raw[i : i + size] for i in range(0, len(raw) - size + 1, size)]


def rank(marks: dict[int, float], mark_key: bytes, user_ids: list[UUID]) -> list[Suspect]:
    """Every account, the best fit first."""
    found = [(score(marks, mark_key, user_id), user_id) for user_id in user_ids]
    found.sort(reverse=True)
    return [Suspect(user_id, value, chance(value, len(found))) for value, user_id in found]


async def trace(
    session: AsyncSession, video_id: UUID, leaked: Path, corners: str | None, start: float | None
) -> None:
    """Print what the copy says."""
    settings = get_settings()
    with all_tenants():
        video = await find_marked(session, video_id)
    if video is None or video.mark_key is None:
        print("This video has no watermark: it was processed while WATERMARK_ENABLED was off.")
        return
    tenant = set_current_tenant(video.tenant_id)
    try:
        with tempfile.TemporaryDirectory(dir=settings.transcode_dir) as folder:
            source = Path(folder) / "source.mp4"
            await create_storage(settings).download_file(video.source_key, source)
            original, copy = await read_frames(source), await read_frames(leaked, corners)
        rate = STEPS / SEGMENT_SECONDS
        at = find_start(copy, original) if start is None else round(start * rate)
        marks = read_marks(copy, original, at, video.mark_key)
        print(f"The copy starts {at / rate:.1f} s into the video. Readable segments: {len(marks)}.")

        suspects = rank(marks, video.mark_key, await list_user_ids(session))[:5]
        people = await get_user_contacts(session, {s.user_id for s in suspects})
        for s in suspects:
            email = people[s.user_id].email if s.user_id in people else "?"
            print(f"{s.score:6.1f}  chance {s.chance:.1e}  {s.user_id}  {email}")
        if suspects and suspects[0].chance < CERTAIN:
            print("RESULT: the first account's copy was leaked.")
        else:
            print("RESULT: not certain. Do not act on it; see the runbook for what to try.")
    finally:
        reset_current_tenant(tenant)


async def main(arguments: argparse.Namespace) -> None:
    """Open the database for one read."""
    import_all_models()
    db = create_database(get_settings())
    try:
        async with db.read_factory() as session:
            await trace(
                session,
                arguments.video_id,
                arguments.leaked,
                arguments.corners,
                arguments.start,
            )
    finally:
        await db.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video_id", type=UUID, help="id of the video in the admin library")
    parser.add_argument("leaked", type=Path, help="the leaked file")
    parser.add_argument(
        "--corners", help="corners of the screen in a phone video: 'x,y x,y x,y x,y'"
    )
    parser.add_argument("--start", type=float, help="second of the lesson where the copy starts")
    asyncio.run(main(parser.parse_args()))
