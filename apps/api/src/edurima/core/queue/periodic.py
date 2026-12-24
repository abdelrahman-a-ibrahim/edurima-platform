"""Running periodic tasks safely with many worker replicas.

Most tasks run once for each tenant, in a transaction of its own (#37).

Each run takes a PostgreSQL transaction-level advisory lock keyed by the
task and tenant. If another worker holds it, this worker skips the run, so a task never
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
from edurima.core.tenancy import all_tenants, reset_current_tenant, set_current_tenant
from edurima.core.tenants.models import Tenant

log = get_logger(__name__)


class PeriodicRunner:
    """Tracks when each task last ran in this process and runs due ones."""

    def __init__(self, tasks: list[PeriodicTask], tenant_id: UUID) -> None:
        """Run ``tasks``; those that are not per tenant run inside ``tenant_id``."""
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
            processed += await self._run_task(factory, task)
        return processed

    async def _run_task(self, factory: async_sessionmaker[AsyncSession], task: PeriodicTask) -> int:
        """Run ``task`` everywhere it belongs; it succeeded if it did in every tenant."""
        if task.per_tenant:
            try:
                async with factory() as session:
                    tenants = list(await session.scalars(select(Tenant.id).order_by(Tenant.id)))
            except Exception:  # noqa: BLE001 (a database outage must not stop the worker)
                log.exception("periodic_task_failed", task=task.name)
                PERIODIC_RUNS.labels(task.name, "error").inc()
                return 0
            results = [await self._run_one(factory, task, tenant) for tenant in tenants]
        else:
            with all_tenants():
                results = [await self._run_one(factory, task, self.tenant_id)]
        if None not in results:
            PERIODIC_LAST_SUCCESS.labels(task.name).set_to_current_time()
        return sum(count or 0 for count in results)

    async def _run_one(
        self, factory: async_sessionmaker[AsyncSession], task: PeriodicTask, tenant_id: UUID
    ) -> int | None:
        """Run ``task`` in one tenant if no other worker is; None means it failed."""
        token = set_current_tenant(tenant_id)
        try:
            async with factory() as session, session.begin():
                # Non-blocking: False means another worker is already running this task.
                got_lock = await session.scalar(
                    select(
                        func.pg_try_advisory_xact_lock(func.hashtext(f"{task.name}:{tenant_id}"))
                    )
                )
                if not got_lock:
                    return 0
                count = await task.func(session)
            PERIODIC_RUNS.labels(task.name, "ok").inc()
            if count:
                log.info(
                    "periodic_task_done",
                    task=task.name,
                    tenant_id=str(tenant_id),
                    processed=count,
                )
            return count
        except Exception:  # noqa: BLE001 (one failing task must not stop the worker)
            log.exception("periodic_task_failed", task=task.name, tenant_id=str(tenant_id))
            PERIODIC_RUNS.labels(task.name, "error").inc()
            return None
        finally:
            reset_current_tenant(token)
