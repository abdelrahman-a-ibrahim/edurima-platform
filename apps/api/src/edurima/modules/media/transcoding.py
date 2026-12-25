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

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

from edurima.modules.media.watermark import (
    A_NAME,
    B_NAME,
    GAIN,
    GRID_HEIGHT,
    GRID_WIDTH,
    STEPS,
    pattern_frames,
)

# Stands for the key in stored playlists; it is not an address.
KEY_URI = "edurima:key"
PLAYLIST = "index.m3u8"
POSTER = "poster.jpg"
SEGMENT_SECONDS = 6
# Longer than any lecture; stops a broken file from keeping the machine busy.
MAX_DURATION_SECONDS = 12 * 3600
_AUDIO_KBPS = 128
# Size of an MPEG transport stream packet.
_TS_PACKET = 188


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
    # The secret of the watermark (#165); empty when the video has none.
    mark_key: bytes | None = None


async def run_tool(*command: str) -> bytes:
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
        out = await run_tool(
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
    source: Path,
    info: SourceInfo,
    out: Path,
    key_info: Path,
    threads: int,
    mark: Path | None = None,
    names_like: str = A_NAME,
) -> list[str]:
    """One ffmpeg run that decodes once and encodes every quality.

    ``mark`` holds the faint pictures of the watermark (#165), one segment long.
    """
    planned = plan(info)
    # Decode once, then make one picture stream per quality.
    names = "".join(f"[in{i}]" for i in range(len(planned)))
    done = "p" if mark else "v"
    scales = ";".join(
        f"[in{i}]scale={r.width}:{r.height},setsar=1,format=yuv420p[{done}{i}]"
        for i, (_, r) in enumerate(planned)
    )
    command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    command += _input(source)
    if mark:
        # Repeats for ever, in step with the segments; "blend" ends with the video.
        command += ["-protocol_whitelist", "file", "-f", "rawvideo", "-pix_fmt", "yuv420p"]
        command += ["-video_size", f"{GRID_WIDTH}x{GRID_HEIGHT}"]
        command += ["-framerate", f"{STEPS}/{SEGMENT_SECONDS}", "-stream_loop", "-1"]
        command += ["-i", str(mark)]
        copies = "".join(f"[mark{i}]" for i in range(len(planned)))
        scales += f";[1:v]split={len(planned)}{copies}"
        for i, (_, r) in enumerate(planned):
            # "grainmerge" adds the picture and takes away its grey (128).
            scales += (
                f";[mark{i}]scale={r.width}:{r.height}:flags=bicubic,"
                f"lutyuv=y='128+round((val-128)*{GAIN})'[m{i}]"
                f";[p{i}][m{i}]blend=all_mode=grainmerge:shortest=1,format=yuv420p[v{i}]"
            )
    command += ["-filter_complex_threads", "1"]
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
    command += ["-hls_segment_filename", str(out / "%v" / f"{names_like}%05d.ts")]
    return [*command, "-var_stream_map", streams, str(out / "%v" / PLAYLIST)]


def allow_joins(segment: bytes) -> bytes:
    """Say at the start of an MPEG-TS segment that its packet counters start anew (#165).

    Every track numbers its packets 0 to 15, and the two versions of a segment
    don't have the same number of packets. Without this note a strict player takes
    the jump between two versions for a damaged stream. The note is a packet
    without content per track, with the standard's "discontinuity" flag.
    """
    seen: set[int] = set()
    notes = []
    for at in range(0, len(segment), _TS_PACKET):
        header = segment[at : at + 4]
        track = (header[1] & 0x1F) << 8 | header[2]
        # Only packets with content are numbered.
        if track in seen or not header[3] & 0x10:
            continue
        seen.add(track)
        before = (header[3] - 1) & 0x0F
        note = bytes([0x47, track >> 8, track & 0xFF, 0x20 | before, _TS_PACKET - 5, 0x80])
        notes.append(note.ljust(_TS_PACKET, b"\xff"))
    return b"".join(notes) + segment


def _rewrite_segments(folder: Path, content_key: bytes) -> None:
    """Apply ``allow_joins`` to every encrypted segment of a folder."""
    for path in folder.glob("*.ts"):
        # Without an explicit start value, HLS uses the segment's number.
        number = int(path.stem.rsplit("_", 1)[1])
        # HLS allows no other mode for whole segments (RFC 8216, METHOD=AES-128). The
        # files are the ones ffmpeg just wrote here, so there is nothing to authenticate.
        # nosemgrep
        cipher = Cipher(algorithms.AES128(content_key), modes.CBC(number.to_bytes(16, "big")))
        opener, unpad = cipher.decryptor(), PKCS7(128).unpadder()
        clear = unpad.update(opener.update(path.read_bytes()) + opener.finalize())
        clear = allow_joins(clear + unpad.finalize())
        closer, pad = cipher.encryptor(), PKCS7(128).padder()
        padded = pad.update(clear) + pad.finalize()
        path.write_bytes(closer.update(padded) + closer.finalize())


async def _second_version(
    command: list[str], renditions: list[Rendition], out: Path, content_key: bytes
) -> None:
    """Encode the other version of every segment and put it next to the first one (#165)."""
    await run_tool(*command)
    for rendition in renditions:
        folder, other = out / rendition.name, out.parent / "other" / rendition.name
        # The viewer's playlist mixes both versions, so they must line up exactly.
        ours = (folder / PLAYLIST).read_text()
        if (other / PLAYLIST).read_text().replace(B_NAME, A_NAME) != ours:
            raise RuntimeError(f"the two versions of {rendition.name} do not line up")
        for segment in other.glob("*.ts"):
            segment.rename(folder / segment.name)
        await asyncio.to_thread(_rewrite_segments, folder, content_key)


async def transcode(
    source: Path, out: Path, scratch: Path, *, threads: int = 0, watermark: bool = False
) -> Transcoded:
    """Fill ``out`` with the stream of ``source``; ``scratch`` holds the key meanwhile.

    ``watermark`` makes two versions of every segment (#165): twice the work and
    twice the storage.
    """
    info = await probe(source)
    # A new random key per run. ffmpeg reads it from a file; it never goes to storage.
    content_key = secrets.token_bytes(16)
    key_file, key_info = scratch / "key", scratch / "key.info"
    key_file.write_bytes(content_key)  # noqa: ASYNC240 (16 bytes)
    key_info.write_text(f"{KEY_URI}\n{key_file}\n")  # noqa: ASYNC240
    renditions = [rendition for _, rendition in plan(info)]
    for rendition in renditions:
        (out / rendition.name).mkdir(parents=True, exist_ok=True)
    mark_key = secrets.token_bytes(32) if watermark else None
    if mark_key is None:
        await run_tool(*_hls_command(source, info, out, key_info, threads))
    else:
        mark = scratch / "mark.yuv"
        mark.write_bytes(pattern_frames(mark_key, inverted=False))  # noqa: ASYNC240 (40 kB)
        await run_tool(*_hls_command(source, info, out, key_info, threads, mark))
        other = out.parent / "other"
        for rendition in renditions:
            (other / rendition.name).mkdir(parents=True, exist_ok=True)
        mark.write_bytes(pattern_frames(mark_key, inverted=True))  # noqa: ASYNC240
        command = _hls_command(source, info, other, key_info, threads, mark, B_NAME)
        await _second_version(command, renditions, out, content_key)
    # The poster: a frame a little into the video, past any black opening.
    await run_tool(
        *("ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{info.duration_seconds / 10}"),
        *(*_input(source), "-frames:v", "1", "-vf", "scale=-2:'min(720,ih)'", "-q:v", "4"),
        str(out / POSTER),
    )
    return Transcoded(info, renditions, content_key, mark_key)
