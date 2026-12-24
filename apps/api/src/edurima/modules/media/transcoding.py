"""MP4 to encrypted HLS with ffmpeg (#13). Files in, files out: no database, no storage.

The result is one folder per quality with a playlist and six-second segments,
encrypted with AES-128, plus a poster image. The playlists name the key only as
``KEY_URI``: the API replaces it, and signs the segment names, when an enrolled
student asks for a playlist (#14).
"""

import asyncio
import contextlib
import json
import secrets
from dataclasses import dataclass
from pathlib import Path

# Stands for the key in stored playlists; it is not an address.
KEY_URI = "edurima:key"
PLAYLIST = "index.m3u8"
POSTER = "poster.jpg"
SEGMENT_SECONDS = 6
# Longer than any lecture; stops a broken file from keeping the machine busy.
MAX_DURATION_SECONDS = 12 * 3600
_AUDIO_KBPS = 128


class UnsupportedVideoError(Exception):
    """The file can't be read as a video: trying again won't help."""


@dataclass(frozen=True)
class Rung:
    """One quality of the ladder."""

    height: int
    # Highest video bitrate, in kbit/s; quiet slides use far less.
    max_kbps: int


# Screen recordings of code and slides: text stays sharp at these rates.
LADDER = (Rung(360, 700), Rung(720, 2500), Rung(1080, 4800))


@dataclass(frozen=True)
class SourceInfo:
    """What the uploaded file contains."""

    # As shown on screen, so a rotated phone video is taller than wide.
    width: int
    height: int
    duration_seconds: float
    has_audio: bool


@dataclass(frozen=True)
class Rendition:
    """One finished quality."""

    name: str
    width: int
    height: int
    # Bits per second for the master playlist: the most a player must sustain.
    bandwidth: int


@dataclass(frozen=True)
class Transcoded:
    """Everything the run produced besides the files."""

    source: SourceInfo
    renditions: list[Rendition]
    content_key: bytes


async def _run(*command: str) -> bytes:
    """Run a program and return its output; kill it when this task is cancelled."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await process.communicate()
    finally:
        # Cancelled (video deleted, or the pod must stop): leave nothing running.
        if process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
            await process.wait()
    if process.returncode != 0:
        # The end of ffmpeg's messages names the reason.
        tail = err.decode(errors="replace").strip()[-800:]
        raise RuntimeError(f"{command[0]} exited with {process.returncode}: {tail}")
    return out


def _input(source: Path) -> list[str]:
    """Options that read the upload as an MP4 and nothing else.

    A crafted file could otherwise make ffmpeg follow a playlist to other files
    or addresses. Only local files and the MP4 reader are allowed.
    """
    return ["-protocol_whitelist", "file", "-f", "mov", "-i", str(source)]


async def probe(source: Path) -> SourceInfo:
    """Read the size, length and tracks of the upload.

    Raises:
        UnsupportedVideoError: Not an MP4 with a video track of a sane length.
    """
    try:
        out = await _run(
            "ffprobe",
            "-v",
            "error",
            "-of",
            "json",
            "-show_streams",
            "-show_format",
            *_input(source),
        )
        found = json.loads(out)
        streams = found["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        width, height = int(video["width"]), int(video["height"])
        duration = float(found["format"]["duration"])
    except (RuntimeError, ValueError, KeyError, StopIteration) as error:
        raise UnsupportedVideoError(str(error)) from error
    if min(width, height) < 16 or not 0 < duration <= MAX_DURATION_SECONDS:
        raise UnsupportedVideoError(f"{width}x{height}, {duration} s")
    # Phones store a turned picture plus an angle; ffmpeg turns it back.
    angle = next((d["rotation"] for d in video.get("side_data_list", []) if "rotation" in d), 0)
    if int(angle) % 180:
        width, height = height, width
    return SourceInfo(
        width, height, duration, has_audio=any(s["codec_type"] == "audio" for s in streams)
    )


def plan(source: SourceInfo) -> list[tuple[Rung, Rendition]]:
    """The qualities worth making: never larger than the source, always at least one."""
    rungs = [rung for rung in LADDER if rung.height <= source.height] or [LADDER[0]]
    planned = []
    for rung in rungs:
        # H.264 needs even numbers; the shape of the picture stays the same.
        height = min(rung.height, source.height) // 2 * 2
        width = max(2, round(source.width * height / source.height / 2) * 2)
        # Bitrate peaks at 1.5 times the maximum for a moment; add sound and packaging.
        bandwidth = int((rung.max_kbps * 1.5 + _AUDIO_KBPS) * 1000 * 1.1)
        planned.append((rung, Rendition(f"{rung.height}p", width, height, bandwidth)))
    return planned


def _hls_command(
    source: Path, info: SourceInfo, out: Path, key_info: Path, threads: int
) -> list[str]:
    """One ffmpeg run that decodes once and encodes every quality."""
    planned = plan(info)
    # Decode once, then make one picture stream per quality.
    names = "".join(f"[in{i}]" for i in range(len(planned)))
    scales = ";".join(
        f"[in{i}]scale={r.width}:{r.height},setsar=1,format=yuv420p[v{i}]"
        for i, (_, r) in enumerate(planned)
    )
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    command += [*_input(source), "-filter_complex_threads", "1"]
    command += ["-filter_complex", f"[0:v:0]split={len(planned)}{names};{scales}"]
    for i, (rung, _) in enumerate(planned):
        command += ["-map", f"[v{i}]", f"-maxrate:v:{i}", f"{rung.max_kbps}k"]
        command += [f"-bufsize:v:{i}", f"{rung.max_kbps * 2}k"]
        if info.has_audio:
            command += ["-map", "0:a:0"]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-fpsmax", "30"]
    command += ["-threads", str(threads)]
    # Every segment starts with a full picture at the same time in every
    # quality, so the player can switch between them at any segment.
    command += ["-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_SECONDS})"]
    command += ["-sc_threshold", "0"]
    if info.has_audio:
        command += ["-c:a", "aac", "-b:a", f"{_AUDIO_KBPS}k", "-ac", "2", "-ar", "48000"]
    streams = " ".join(
        f"v:{i},a:{i},name:{r.name}" if info.has_audio else f"v:{i},name:{r.name}"
        for i, (_, r) in enumerate(planned)
    )
    command += ["-f", "hls", "-hls_time", str(SEGMENT_SECONDS), "-hls_playlist_type", "vod"]
    command += ["-hls_flags", "independent_segments", "-hls_key_info_file", str(key_info)]
    command += ["-hls_segment_filename", str(out / "%v" / "seg_%05d.ts")]
    return [*command, "-var_stream_map", streams, str(out / "%v" / PLAYLIST)]


async def transcode(source: Path, out: Path, scratch: Path, *, threads: int = 0) -> Transcoded:
    """Fill ``out`` with the stream of ``source``; ``scratch`` holds the key meanwhile."""
    info = await probe(source)
    # A new random key per run. ffmpeg reads it from a file; it never goes to storage.
    content_key = secrets.token_bytes(16)
    key_file, key_info = scratch / "key", scratch / "key.info"
    key_file.write_bytes(content_key)  # noqa: ASYNC240 (16 bytes)
    key_info.write_text(f"{KEY_URI}\n{key_file}\n")  # noqa: ASYNC240
    renditions = [rendition for _, rendition in plan(info)]
    for rendition in renditions:
        (out / rendition.name).mkdir(parents=True, exist_ok=True)
    await _run(*_hls_command(source, info, out, key_info, threads))
    # The poster: a frame a little into the video, past any black opening.
    await _run(
        *("ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{info.duration_seconds / 10}"),
        *(*_input(source), "-frames:v", "1", "-vf", "scale=-2:'min(720,ih)'", "-q:v", "4"),
        str(out / POSTER),
    )
    return Transcoded(info, renditions, content_key)
