"""Transcoder process: turns uploaded videos into encrypted HLS streams (#13).

``python -m edurima.transcoder`` works through the waiting videos and exits. In
Kubernetes a CronJob starts it every few minutes, so nothing uses memory while
there are no videos, and a deployment never interrupts a running one.
``--watch`` keeps it running and looking for work (local development).

It needs ffmpeg, which only the ``transcoder`` image has.
"""

import argparse
import asyncio
import contextlib
import signal
import tempfile
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from edurima.core.config import Settings, get_settings
from edurima.core.db.session import create_database
from edurima.core.logging import configure_logging, get_logger
from edurima.core.storage import ObjectStorage, create_storage
from edurima.core.tenancy import all_tenants
from edurima.models import import_all_models
from edurima.modules.media import videos
from edurima.modules.media.transcoding import Transcoded, UnsupportedVideoError, transcode

log = get_logger(__name__)

RENEW_SECONDS = 60
POLL_SECONDS = 5
# Segments uploaded at the same time.
UPLOADS = 8
CONTENT_TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".ts": "video/mp2t",
    ".jpg": "image/jpeg",
}


async def _upload_folder(storage: ObjectStorage, folder: Path, prefix: str) -> None:
    """Upload every file under ``folder``, a few at a time."""
    slots = asyncio.Semaphore(UPLOADS)

    async def upload(path: Path) -> None:
        """Upload one file when a slot is free."""
        async with slots:
            key = prefix + path.relative_to(folder).as_posix()
            await storage.upload_file(path, key, content_type=CONTENT_TYPES[path.suffix])

    files = [path for path in folder.rglob("*") if path.is_file()]  # noqa: ASYNC240
    async with asyncio.TaskGroup() as group:
        for path in files:
            group.create_task(upload(path))


async def _produce(storage: ObjectStorage, settings: Settings, work: videos.Work) -> Transcoded:
    """Download, transcode and upload one video in a folder that is always removed."""
    with tempfile.TemporaryDirectory(dir=settings.transcode_dir) as name:
        scratch = Path(name)
        source, out = scratch / "source.mp4", scratch / "out"
        out.mkdir()
        await storage.download_file(work.source_key, source)
        result = await transcode(
            source,
            out,
            scratch,
            threads=settings.transcode_threads,
            watermark=settings.watermark_enabled,
        )
        # Free the disk before the upload: the source can be 20 GiB.
        source.unlink()
        await _upload_folder(storage, out, work.output_prefix)
        return result


async def _keep_claim(factory: async_sessionmaker[AsyncSession], work: videos.Work) -> None:
    """Renew the claim until it is lost (the video was deleted or taken over)."""
    while True:
        await asyncio.sleep(RENEW_SECONDS)
        try:
            async with factory() as session, session.begin():
                if not await videos.renew(session, work):
                    return
        except Exception as error:  # noqa: BLE001 (a short database outage must not stop hours of work)
            log.warning("video_claim_renewal_failed", error=str(error))


async def run_once(
    factory: async_sessionmaker[AsyncSession],
    storage: ObjectStorage,
    settings: Settings,
    stop: asyncio.Event,
) -> bool:
    """Transcode one waiting video; ``False`` when there is none."""
    async with factory() as session, session.begin():
        work = await videos.claim(session)
    if work is None:
        return False
    log.info("video_started", video_id=str(work.video_id))

    # Work until the video is done, the claim is lost or the process must stop.
    job = asyncio.create_task(_produce(storage, settings, work))
    claim = asyncio.create_task(_keep_claim(factory, work))
    stopping = asyncio.create_task(stop.wait())
    try:
        await asyncio.wait({job, claim, stopping}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in (job, claim, stopping):
            task.cancel()
        await asyncio.gather(job, claim, stopping, return_exceptions=True)

    saved = False
    async with factory() as session, session.begin():
        if job.cancelled():
            # After a lost claim this changes nothing: the row has another owner.
            await videos.release(session, work)
            log.warning("video_stopped", video_id=str(work.video_id))
        elif error := job.exception():
            unsupported = isinstance(error, UnsupportedVideoError)
            code = "unsupported_file" if unsupported else "internal"
            await videos.save_failure(session, work, code, final=unsupported)
            log.error("video_failed", video_id=str(work.video_id), error=str(error))
        else:
            result = job.result()
            saved = await videos.save_result(
                session,
                work,
                duration_seconds=result.source.duration_seconds,
                renditions=[asdict(rendition) for rendition in result.renditions],
                content_key=result.content_key,
                mark_key=result.mark_key,
            )
            log.info("video_ready", video_id=str(work.video_id), published=saved)
    # Nothing points at the output of a run that did not end well.
    if not saved:
        await storage.delete_prefix(work.output_prefix)
    return True


async def main(*, watch: bool) -> None:
    """Work until nothing waits (or, with ``watch``, until SIGTERM)."""
    settings = get_settings()
    configure_logging(settings.log_level, pretty=settings.log_pretty)
    import_all_models()
    db = create_database(settings)
    storage = create_storage(settings)
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    try:
        while not stop.is_set():
            # Videos of every tenant, oldest first.
            with all_tenants():
                worked = await run_once(db.write_factory, storage, settings, stop)
            if worked:
                continue
            if not watch:
                break
            # Idle: look again soon, or stop at once when asked.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
    finally:
        await db.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="keep looking for new videos")
    asyncio.run(main(watch=parser.parse_args().watch))
