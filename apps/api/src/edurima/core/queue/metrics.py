"""Prometheus metrics of the worker: jobs, periodic tasks and queue depth (#118).

The worker serves them on ``METRICS_PORT``. Two kinds of numbers:

- Counted as things happen: ``jobs_total``, ``job_duration_seconds`` and
  ``periodic_task_*``. Each worker replica counts its own, so dashboards sum.
- Read from the database every 30 seconds: ``queue_*``. Every replica reports
  the same table, so dashboards take the maximum, not the sum.
"""

from datetime import UTC, datetime, timedelta

from prometheus_client import Counter, Gauge, Histogram
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.models import Job, OutboxEvent
from edurima.core.queue.registry import periodic_task

# --- Counted as things happen -----------------------------------------------------
JOBS = Counter(
    "jobs_total",
    "Background job attempts by outcome: done, queued (will retry), postponed or dead",
    ["kind", "result"],
)
JOB_DURATION = Histogram(
    "job_duration_seconds",
    "Time one job attempt took",
    ["kind"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300),
)
PERIODIC_RUNS = Counter(
    "periodic_task_runs_total", "Periodic task runs by result", ["task", "result"]
)
PERIODIC_LAST_SUCCESS = Gauge(
    "periodic_task_last_success_timestamp_seconds",
    "When the periodic task last finished without an error",
    ["task"],
)

# --- Read from the database -------------------------------------------------------
QUEUE_JOBS = Gauge(
    "queue_jobs",
    "Jobs by state: due (should run now), scheduled (later), running, dead_24h",
    ["state"],
)
QUEUE_OLDEST_DUE = Gauge(
    "queue_oldest_due_age_seconds", "How long the longest-waiting due job has been waiting"
)
OUTBOX_UNPUBLISHED = Gauge(
    "queue_outbox_unpublished", "Domain events not yet turned into jobs by the relay"
)


@periodic_task("core.sample_queue_metrics", every_seconds=30, per_tenant=False)
async def sample_queue_metrics(session: AsyncSession) -> int:
    """Refresh the queue gauges for all tenants; always returns 0 (nothing processed)."""
    now = datetime.now(UTC)
    due = and_(Job.status == "queued", Job.run_at <= now)
    # One query for every state. "dead" is limited to a day: parked jobs stay in
    # the table until retention removes them, and old ones are not news.
    row = (
        await session.execute(
            select(
                func.count().filter(due),
                func.count().filter(Job.status == "queued", Job.run_at > now),
                func.count().filter(Job.status == "running"),
                func.count().filter(
                    Job.status == "dead", Job.updated_at > now - timedelta(hours=24)
                ),
                func.min(Job.run_at).filter(due),
            )
        )
    ).one()
    for state, count in zip(("due", "scheduled", "running", "dead_24h"), row[:4], strict=True):
        QUEUE_JOBS.labels(state).set(count)
    QUEUE_OLDEST_DUE.set((now - row[4]).total_seconds() if row[4] else 0)
    OUTBOX_UNPUBLISHED.set(
        await session.scalar(
            select(func.count()).select_from(OutboxEvent).where(OutboxEvent.published_at.is_(None))
        )
        or 0
    )
    return 0
