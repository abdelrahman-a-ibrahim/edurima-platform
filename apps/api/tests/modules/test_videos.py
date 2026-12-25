"""Course videos (#13): upload in parts, transcoding with real ffmpeg, claims, deletion."""

import asyncio
import shutil
import subprocess
from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update

from edurima import transcoder
from edurima.core.config import Settings
from edurima.core.db.session import create_database
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.core.storage import MemoryStorage
from edurima.main import create_app
from edurima.modules.media import handlers, videos
from edurima.modules.media.models import Video
from edurima.modules.media.transcoding import (
    KEY_URI,
    SourceInfo,
    UnsupportedVideoError,
    plan,
    probe,
    transcode,
)
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings, student  # noqa: F401

requires_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")


# --- ffmpeg -------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def make_mp4(tmp_path_factory: pytest.TempPathFactory) -> Callable[..., Path]:
    """Make a short test video of any size."""

    def make(size: str = "1280x720", seconds: int = 8, *, sound: bool = True) -> Path:
        """Moving test picture, with a tone unless ``sound`` is off."""
        path = tmp_path_factory.mktemp("video") / "in.mp4"
        tone = ["-f", "lavfi", "-i", f"sine=duration={seconds}"] if sound else []
        subprocess.run(  # noqa: S603 (fixed command)
            ["ffmpeg", "-loglevel", "error", "-f", "lavfi"]  # noqa: S607
            + ["-i", f"testsrc=duration={seconds}:size={size}:rate=10", *tone]
            + ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)],
            check=True,
        )
        return path

    return make


def test_no_quality_is_larger_than_the_source() -> None:
    names = lambda w, h: [r.name for _, r in plan(SourceInfo(w, h, 1, has_audio=True))]  # noqa: E731
    assert names(1920, 1080) == ["360p", "720p", "1080p"]
    assert names(1280, 720) == ["360p", "720p"]
    # A tiny video still gets one quality, at its own size.
    [(_, tiny)] = plan(SourceInfo(321, 241, 1, has_audio=False))
    assert (tiny.width, tiny.height) == (320, 240)


@requires_ffmpeg
def test_the_stream_is_encrypted_and_plays(make_mp4: Callable[..., Path], tmp_path: Path) -> None:
    out = tmp_path / "out"
    result = asyncio.run(transcode(make_mp4(), out, tmp_path))
    assert [r.name for r in result.renditions] == ["360p", "720p"]
    assert result.source.duration_seconds == pytest.approx(8, abs=0.3)
    assert (out / "poster.jpg").read_bytes().startswith(b"\xff\xd8\xff")
    for rendition in result.renditions:
        folder = out / rendition.name
        playlist = (folder / "index.m3u8").read_text()
        # Two segments (6 s and 2 s), a finished list, and a key without an address.
        assert f'METHOD=AES-128,URI="{KEY_URI}"' in playlist
        assert playlist.count("#EXTINF") == 2
        assert playlist.rstrip().endswith("#EXT-X-ENDLIST")
        # Unreadable as stored; with the key it is an MPEG transport stream.
        stored = (folder / "seg_00001.ts").read_bytes()
        decryptor = Cipher(
            algorithms.AES128(result.content_key), modes.CBC((1).to_bytes(16, "big"))
        ).decryptor()
        clear = decryptor.update(stored)
        assert stored[0] != 0x47 or stored[188] != 0x47
        assert (clear[0], clear[188]) == (0x47, 0x47)


@requires_ffmpeg
def test_a_video_without_sound_works(make_mp4: Callable[..., Path], tmp_path: Path) -> None:
    result = asyncio.run(transcode(make_mp4("640x360", 2, sound=False), tmp_path / "o", tmp_path))
    assert (tmp_path / "o" / "360p" / "seg_00000.ts").exists()
    assert not result.source.has_audio


@requires_ffmpeg
def test_only_real_mp4_files_are_read(tmp_path: Path) -> None:
    """A playlist named .mp4 must not make ffmpeg open other files."""
    secret = tmp_path / "secret.ts"
    secret.write_bytes(b"secret")
    trap = tmp_path / "trap.mp4"
    trap.write_text(f"#EXTM3U\n#EXTINF:1,\nfile://{secret}\n#EXT-X-ENDLIST\n")
    with pytest.raises(UnsupportedVideoError):
        asyncio.run(probe(trap))


# --- Upload API -----------------------------------------------------------------------------
@pytest.fixture
def client(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """The API with an in-memory bucket."""
    # Only this test's videos are there, so the transcoder finds nothing else. A lesson
    # another test left behind would block deleting its video.
    _db(lambda s: s.execute(text("DELETE FROM lessons")))
    _db(lambda s: s.execute(text("DELETE FROM videos")))
    with TestClient(create_app(app_settings)) as c:
        c.headers.update(_admin_headers(app_settings))
        yield c


def _storage(client: TestClient) -> MemoryStorage:
    """The app's bucket."""
    storage = client.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    return storage


def _upload(client: TestClient, data: bytes, *, announced: int | None = None) -> str:
    """Upload ``data`` the way the admin page does; return the video's id."""
    started = client.post("/admin/videos", json={"title": "Pods", "size": announced or len(data)})
    assert started.status_code == 201, started.text
    video_id = started.json()["video"]["id"]
    urls = client.post(f"/admin/videos/{video_id}/parts", json={"numbers": [1]})
    assert urls.json()[0]["url"].startswith("memory://part/")
    upload_id = _row(video_id).upload_id
    assert upload_id is not None
    _storage(client).parts[upload_id][1] = data
    assert client.post(f"/admin/videos/{video_id}/complete").status_code == 200
    return str(video_id)


def _row(video_id: str) -> Video:
    """The stored video."""
    found = _db(lambda s: s.scalar(select(Video).where(Video.id == UUID(video_id))))
    assert isinstance(found, Video)
    return found


def _with_db(settings: Settings, use: Callable[[Any], Awaitable[Any]]) -> Any:
    """Run ``use(session_factory)`` on a fresh engine."""

    async def run() -> Any:
        """Open, use, close."""
        db = create_database(settings)
        try:
            return await use(db.write_factory)
        finally:
            await db.dispose()

    return asyncio.run(run())


def _transcode_next(client: TestClient, settings: Settings) -> bool:
    """One pass of the transcoder process."""
    return bool(
        _with_db(
            settings,
            lambda factory: transcoder.run_once(
                factory, _storage(client), settings, asyncio.Event()
            ),
        )
    )


@requires_db
def test_only_admins_manage_videos(
    client: TestClient,
    student: TestClient,  # noqa: F811
) -> None:
    assert client.get("/admin/videos", headers={"Authorization": ""}).status_code == 401
    assert student.get("/admin/videos").status_code == 403


@requires_db
@requires_ffmpeg
def test_an_upload_becomes_a_stream(
    client: TestClient,
    app_settings: Settings,  # noqa: F811
    make_mp4: Callable[..., Path],
) -> None:
    video_id = _upload(client, make_mp4("640x360", 2).read_bytes())
    assert _row(video_id).status == "uploaded"
    assert _transcode_next(client, app_settings)
    # Nothing else is waiting.
    assert not _transcode_next(client, app_settings)
    shown = client.get("/admin/videos").json()[0]
    assert (shown["id"], shown["status"], shown["qualities"]) == (video_id, "ready", [360])
    # The key is never in an answer of the admin API.
    assert "content_key" not in shown
    row = _row(video_id)
    assert row.content_key is not None
    assert len(row.content_key) == 16
    keys = {k.removeprefix(str(row.output_prefix)) for k in _storage(client).objects}
    assert {"poster.jpg", "360p/index.m3u8", "360p/seg_00000.ts"} <= keys


@requires_db
@requires_ffmpeg
def test_a_file_that_is_not_a_video_fails_and_can_be_deleted(
    client: TestClient,
    app_settings: Settings,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    video_id = _upload(client, b"not a video")
    assert _transcode_next(client, app_settings)
    row = _row(video_id)
    assert (row.status, row.error) == ("failed", "unsupported_file")
    # The admin may try again with the same file, or delete it with its files.
    assert client.post(f"/admin/videos/{video_id}/retry").json()["status"] == "uploaded"
    assert client.delete(f"/admin/videos/{video_id}").status_code == 204
    assert client.delete(f"/admin/videos/{video_id}").status_code == 404
    jobs = _db(
        lambda s: s.scalars(
            select(Job).where(Job.kind == videos.DELETE_JOB, Job.payload["prefix"].astext != "")
        )
    )
    prefix = next(j.payload["prefix"] for j in jobs if video_id in j.payload["prefix"])
    monkeypatch.setattr(handlers, "get_storage", lambda: _storage(client))
    context = JobContext(uuid4(), None, 1, None)  # type: ignore[arg-type]
    asyncio.run(handlers.delete_video_files(context, {"prefix": prefix}))
    assert _storage(client).objects == {}


@requires_db
def test_an_incomplete_upload_is_refused(client: TestClient) -> None:
    video_id = _upload(client, b"half", announced=8)
    row = _row(video_id)
    assert (row.status, row.error) == ("failed", "incomplete_upload")
    assert client.post(f"/admin/videos/{video_id}/retry").status_code == 409
    # A finished upload gives out no more URLs.
    parts = client.post(f"/admin/videos/{video_id}/parts", json={"numbers": [1]})
    assert parts.status_code == 409


@requires_db
def test_size_and_part_numbers_are_checked(client: TestClient) -> None:
    huge = client.post("/admin/videos", json={"title": "x", "size": 10**12})
    assert huge.status_code == 400
    started = client.post("/admin/videos", json={"title": "x", "size": videos.PART_BYTES + 1})
    assert started.json()["part_count"] == 2
    video_id = started.json()["video"]["id"]
    assert client.post(f"/admin/videos/{video_id}/parts", json={"numbers": [3]}).status_code == 400


# --- Claims and cleanup ------------------------------------------------------------------------
@requires_db
def test_a_dead_run_is_replaced_and_cannot_save(
    client: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    video_id = _upload(client, b"data")

    async def scenario(factory: Any) -> None:
        """The first run dies, a second takes over, then the first wakes up."""
        async with factory() as s, s.begin():
            first = await videos.claim(s)
            assert first is not None
            # While the claim lives nobody else gets the video.
            assert await videos.claim(s) is None
            await _expire(s, video_id)
            second = await videos.claim(s)
            assert second is not None
            assert second.output_prefix != first.output_prefix
            result: dict[str, Any] = {
                "duration_seconds": 1.0,
                "renditions": [],
                "content_key": b"k" * 16,
            }
            assert not await videos.renew(s, first)
            assert not await videos.save_result(s, first, **result)
            assert await videos.save_result(s, second, **result)

    _with_db(app_settings, scenario)
    assert _row(video_id).status == "ready"


async def _expire(session: Any, video_id: str) -> None:
    """Pretend the claim ran out."""
    past = datetime.now(UTC) - timedelta(seconds=1)
    await session.execute(
        update(Video).where(Video.id == UUID(video_id)).values(claimed_until=past)
    )


@requires_db
def test_a_video_that_keeps_crashing_is_given_up(
    client: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    video_id = _upload(client, b"data")

    async def scenario(factory: Any) -> None:
        """Every run dies without a word."""
        async with factory() as s, s.begin():
            for _ in range(videos.MAX_ATTEMPTS):
                assert await videos.claim(s) is not None
                await _expire(s, video_id)
            assert await videos.claim(s) is None

    _with_db(app_settings, scenario)
    assert _row(video_id).error == "transcoder_crashed"


@requires_db
def test_stopping_gives_the_video_back(
    client: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    """A stopped pod does not cost the video one of its attempts."""
    video_id = _upload(client, b"data")

    async def scenario(factory: Any) -> None:
        """The process was already told to stop when it got the video."""
        stop = asyncio.Event()
        stop.set()

        class SlowStorage(MemoryStorage):
            """Never finishes a download."""

            async def download_file(self, key: str, path: Path) -> None:
                """Wait forever."""
                await asyncio.sleep(3600)

        await transcoder.run_once(factory, SlowStorage(), app_settings, stop)

    _with_db(app_settings, scenario)
    row = _row(video_id)
    assert (row.status, row.attempts, row.claim_id) == ("uploaded", 0, None)


@requires_db
def test_abandoned_uploads_are_dropped(
    client: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    ids = [
        client.post("/admin/videos", json={"title": t, "size": 4}).json()["video"]["id"]
        for t in ("old", "new")
    ]
    old = datetime.now(UTC) - timedelta(hours=49)
    _db(lambda s: s.execute(update(Video).where(Video.id == UUID(ids[0])).values(created_at=old)))

    async def sweep(factory: Any) -> int:
        """One run of the hourly task."""
        async with factory() as s, s.begin():
            return await videos.drop_abandoned_uploads(s, _storage(client), app_settings)

    assert _with_db(app_settings, sweep) == 1
    assert [v["title"] for v in client.get("/admin/videos").json()] == ["new"]
    assert len(_storage(client).parts) == 1
