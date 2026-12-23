"""Background worker process: relays outbox events and runs jobs.

Run with ``python -m edurima.worker``. In Kubernetes it is a separate
Deployment from the API, so it scales independently (more replicas = more
throughput; ``SKIP LOCKED`` keeps them from colliding). It stops gracefully on
SIGTERM: it finishes the current batch, then exits.
"""

import asyncio
import contextlib
import signal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from edurima.core.config import get_settings
from edurima.core.db.session import create_database
from edurima.core.logging import configure_logging, get_logger
from edurima.core.observability import start_metrics_server
from edurima.core.queue.periodic import PeriodicRunner
from edurima.core.queue.postgres import claim_jobs, relay_outbox, run_job
from edurima.core.queue.registry import periodic_tasks
from edurima.handlers import register_all_handlers
from edurima.models import import_all_models

log = get_logger(__name__)

# How long to wait before polling again when there is nothing to do.
IDLE_POLL_SECONDS = 1.0


async def work_once(db_factory: async_sessionmaker[AsyncSession], batch: int = 10) -> int:
    """Relay pending events, then run one batch of due jobs.

    Returns:
        Number of events relayed plus jobs run (0 means the worker is idle).
    """
    relayed = await relay_outbox(db_factory)
    jobs = await claim_jobs(db_factory, batch)
    for job in jobs:
        await run_job(db_factory, job)
    return relayed + len(jobs)


def bootstrap() -> None:
    """Load every ORM model and register every job handler.

    All models must be imported before the first query: foreign keys between
    modules (e.g. outbox_events -> tenants) only resolve when both tables are
    known to SQLAlchemy.
    """
    import_all_models()
    register_all_handlers()


async def main() -> None:
    """Loop until SIGTERM/SIGINT, sleeping briefly when idle."""
    settings = get_settings()
    configure_logging(settings.log_level, pretty=settings.log_pretty)
    bootstrap()
    db = create_database(settings)

    # Graceful shutdown: set a flag on SIGTERM/SIGINT; the loop exits after the batch.
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    # Metrics for Prometheus on an internal port, when one is set (#118).
    stop_metrics = start_metrics_server(settings.metrics_port) if settings.metrics_port else None
    periodic = PeriodicRunner(periodic_tasks(), settings.default_tenant_id)
    log.info("worker_started")
    try:
        while not stop.is_set():
            done = await work_once(db.write_factory)
            done += await periodic.run_due(db.write_factory)
            # Idle: wait a bit (or until shutdown is requested).
            if done == 0:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=IDLE_POLL_SECONDS)
    finally:
        if stop_metrics is not None:
            stop_metrics()
        await db.dispose()
        log.info("worker_stopped")


if __name__ == "__main__":
    asyncio.run(main())
