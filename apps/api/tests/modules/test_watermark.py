"""The invisible watermark (#165): personal playlists, and finding a leak's account."""

import asyncio
import math
import random
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from edurima.modules.media.models import Video
from edurima.modules.media.streams import personal
from edurima.modules.media.transcoding import KEY_URI, transcode
from edurima.modules.media.watermark import (
    A_NAME,
    B_NAME,
    GRID_HEIGHT,
    GRID_WIDTH,
    STEPS,
    fade,
    find_start,
    pattern,
    read_marks,
    variants,
)
from edurima.trace import CERTAIN, rank, read_frames
from tests.modules.test_videos import make_mp4, requires_ffmpeg  # noqa: F401

KEY = bytes(range(32))
VIEWER = UUID(int=7)
OTHERS = [UUID(int=i) for i in range(100, 2100)]


def _playlist(segments: int) -> str:
    """A stored playlist."""
    names = "".join(f"#EXTINF:6.0,\n{A_NAME}{i:05}.ts\n" for i in range(segments))
    return f"#EXTM3U\n{names}#EXT-X-ENDLIST\n"


def test_every_viewer_has_their_own_mix() -> None:
    video = Video(mark_key=KEY)
    mine = personal(video, _playlist(200), VIEWER)
    assert mine == personal(video, _playlist(200), VIEWER)
    # Same places and lengths; about half of the segments in the other version.
    assert mine.replace(B_NAME, A_NAME).splitlines() == _playlist(200).splitlines()
    assert 70 < mine.count(B_NAME) < 130
    theirs = personal(video, _playlist(200), uuid4())
    differ = sum(a != b for a, b in zip(mine.splitlines(), theirs.splitlines(), strict=True))
    assert differ > 60
    # Another video of the same viewer says nothing about this one.
    assert variants(KEY, VIEWER, 200) != variants(KEY[::-1], VIEWER, 200)
    # Videos from before the watermark stay as they are.
    assert personal(Video(mark_key=None), _playlist(3), VIEWER) == _playlist(3)


def test_the_pattern_is_balanced_and_gentle() -> None:
    shape = pattern(KEY)
    assert abs(sum(shape)) < 1e-6 and max(map(abs, shape)) == pytest.approx(1)
    # Nothing jumps where two segments meet.
    assert fade(0) == 0 and fade(1) == pytest.approx(0) and fade(0.5) == 1


def _copy(segments: int, *, noise: float) -> tuple[list[bytes], list[bytes]]:
    """The original and a viewer's copy, both as small pictures.

    The copy is darker, has less contrast, a stain, and noise far above the mark.
    """
    dice = random.Random(1)  # noqa: S311 (a repeatable test, not a secret)
    shape, mix = pattern(KEY), variants(KEY, VIEWER, segments)
    cells = GRID_WIDTH * GRID_HEIGHT
    original, leaked = [], []
    slide = [128.0] * cells
    for i in range(segments * STEPS):
        # A new slide now and then.
        if dice.random() < 0.08:
            slide = [dice.uniform(60, 200)] * (cells // 2) + [dice.uniform(60, 200)] * (cells // 2)
        original.append(bytes(int(v) for v in slide))
        mark = (-1 if mix[i // STEPS] else 1) * fade((i % STEPS + 0.5) / STEPS)
        leaked.append(
            bytes(
                round(20 + 0.7 * (v + mark * p) + (6 if at % GRID_WIDTH < 9 else 0) + noisy)
                for at, (v, p) in enumerate(zip(slide, shape, strict=True))
                for noisy in (dice.gauss(0, noise),)
            )
        )
    return original, leaked


def test_a_cut_and_noisy_copy_names_its_viewer() -> None:
    original, leaked = _copy(60, noise=3)
    # Someone cut the first 7 seconds.
    leaked = leaked[14:]
    start = find_start(leaked, original)
    assert start == 14
    marks = read_marks(leaked, original, start, KEY)
    first, second = rank(marks, KEY, [*OTHERS, VIEWER])[:2]
    assert first.user_id == VIEWER and first.chance < CERTAIN
    assert second.chance > CERTAIN


def test_a_recorder_started_before_the_video() -> None:
    original, leaked = _copy(60, noise=3)
    # Ten seconds of something else come first.
    leaked = [bytes([40]) * len(original[0])] * 20 + leaked
    start = find_start(leaked, original)
    assert start == -20
    best = rank(read_marks(leaked, original, start, KEY), KEY, [*OTHERS, VIEWER])[0]
    assert best.user_id == VIEWER and best.chance < CERTAIN


def test_nobody_is_named_without_proof() -> None:
    original, leaked = _copy(60, noise=3)
    # The viewer is not among the accounts, or the video is a different one.
    assert rank(read_marks(leaked, original, 0, KEY), KEY, OTHERS)[0].chance > CERTAIN
    other = KEY[::-1]
    everyone = [*OTHERS, VIEWER]
    assert rank(read_marks(leaked, original, 0, other), other, everyone)[0].chance > CERTAIN
    # The original itself, or a copy too short to say anything.
    assert rank(read_marks(original, original, 0, KEY), KEY, everyone)[0].score == 0
    short = read_marks(leaked[: STEPS * 6], original, 0, KEY)
    assert rank(short, KEY, everyone)[0].chance > CERTAIN


@requires_ffmpeg
def test_the_two_versions_line_up_and_can_be_read(
    make_mp4: Callable[..., Path],  # noqa: F811
    tmp_path: Path,
) -> None:
    """Real encoding: mix the versions for a viewer, compress again, read the bits."""
    source, out = make_mp4("640x360", 48), tmp_path / "out"
    result = asyncio.run(transcode(source, out, tmp_path, watermark=True))
    assert result.mark_key is not None
    folder = out / "360p"
    mix = variants(result.mark_key, VIEWER, 8)
    stored = (folder / "index.m3u8").read_text()
    (tmp_path / "clear.key").write_bytes(result.content_key)
    mine = personal(Video(mark_key=result.mark_key), stored, VIEWER)
    (folder / "mine.m3u8").write_text(mine.replace(KEY_URI, str(tmp_path / "clear.key")))
    leaked = tmp_path / "leaked.mp4"
    done = subprocess.run(  # noqa: S603 (fixed command)
        ["ffmpeg", "-loglevel", "warning", "-allowed_extensions", "ALL"]  # noqa: S607
        + ["-i", str(folder / "mine.m3u8"), "-vf", "scale=480:270", "-crf", "28", str(leaked)],
        check=True,
        capture_output=True,
        text=True,
    )
    # No gap or broken picture where the versions meet.
    assert not re.search("error|corrupt|discontinu|invalid", done.stderr, re.IGNORECASE)

    async def both() -> tuple[list[bytes], list[bytes]]:
        """Read the original and the copy."""
        return await read_frames(source), await read_frames(leaked)

    original, copy = asyncio.run(both())
    assert math.isclose(len(original), len(copy), abs_tol=1)
    marks = read_marks(copy, original, 0, result.mark_key)
    right = sum((mark > 0) == mix[segment] for segment, mark in marks.items())
    assert len(marks) == 8 and right >= 7
