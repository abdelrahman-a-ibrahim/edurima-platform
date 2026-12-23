"""Running periodic tasks safely with many worker replicas.

Each run takes a PostgreSQL transaction-level advisory lock keyed by the task
name. If another worker holds it, this worker skips the run, so a task never
runs twice at the same moment, no matter how many replicas exist. The lock is
released automatically when the transaction ends (even if the worker crashes).
"""

import time
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from edurima.core.logging import get_logger
from edurima.core.queue.metrics import PERIODIC_LAST_SUCCESS, PERIODIC_RUNS
from edurima.core.queue.registry import PeriodicTask
from edurima.core.tenancy import reset_current_tenant, set_current_tenant

log = get_logger(__name__)


class PeriodicRunner:
    """Tracks when each task last ran in this process and runs due ones."""

    def __init__(self, tasks: list[PeriodicTask], tenant_id: UUID) -> None:
        """Run ``tasks`` inside ``tenant_id`` (per-tenant iteration comes with #37)."""
        self.tasks = tasks
        self.tenant_id = tenant_id
        self._last_run: dict[str, float] = {}

    async def run_due(self, factory: async_sessionmaker[AsyncSession]) -> int:
        """Run every task whose interval has passed; return total items processed."""
        processed = 0
        now = time.monotonic()
        for task in self.tasks:
            if now - self._last_run.get(task.name, 0.0) < task.every_seconds:
                continue
            self._last_run[task.name] = now
            processed += await self._run_one(factory, task)
        return processed

    async def _run_one(self, factory: async_sessionmaker[AsyncSession], task: PeriodicTask) -> int:
        """Run ``task`` once if no other worker is running it right now."""
        token = set_current_tenant(self.tenant_id)
        try:
            async with factory() as session, session.begin():
                # Non-blocking: False means another worker is already running this task.
                got_lock = await session.scalar(
                    select(func.pg_try_advisory_xact_lock(func.hashtext(task.name)))
                )
                if not got_lock:
                    return 0
                count = await task.func(session)
            PERIODIC_RUNS.labels(task.name, "ok").inc()
            PERIODIC_LAST_SUCCESS.labels(task.name).set_to_current_time()
            if count:
                log.info("periodic_task_done", task=task.name, processed=count)
            return count
        except Exception:  # noqa: BLE001 (one failing task must not stop the worker)
            log.exception("periodic_task_failed", task=task.name)
            PERIODIC_RUNS.labels(task.name, "error").inc()
            return 0
        finally:
            reset_current_tenant(token)
