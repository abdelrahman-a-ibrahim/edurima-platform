"""PostgreSQL implementation of the queue and the outbox relay.

Why PostgreSQL first: zero extra infrastructure, and enqueueing inside the
caller's transaction is atomic with the data change. The public functions
(``enqueue``, ``relay_outbox``, ``claim_jobs``, ``run_job``) are the only
place that knows jobs live in PostgreSQL, so swapping to SQS or Kafka later
means a new adapter with the same functions, not changes in business modules.
"""

import random
import time
from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from edurima.core.logging import get_logger
from edurima.core.queue import registry
from edurima.core.queue.metrics import JOB_DURATION, JOBS
from edurima.core.queue.models import Job, OutboxEvent
from edurima.core.tenancy import current_tenant, reset_current_tenant, set_current_tenant

log = get_logger(__name__)

# A claimed job must finish within this lease, or another worker takes it over.
LEASE = timedelta(minutes=5)
# Retry backoff bounds (exponential with jitter).
BACKOFF_BASE_SECONDS = 10
BACKOFF_MAX = timedelta(hours=1)


def _now() -> datetime:
    """Current UTC time (a function so tests can reason about ordering)."""
    return datetime.now(UTC)


def _recipient(payload: dict[str, Any]) -> str | None:
    """The address in a job's payload, as every email job names it (#488)."""
    address = payload.get("email")
    # Too long to be an address: the email itself will fail and say so.
    return address.lower() if isinstance(address, str) and 0 < len(address) <= 254 else None


async def enqueue(
    session: AsyncSession,
    kind: str,
    payload: dict[str, Any],
    *,
    tenant_id: UUID | None = None,
    run_at: datetime | None = None,
    dedupe_key: str | None = None,
    max_attempts: int = 8,
) -> None:
    """Add a job inside the caller's transaction (it exists only if they commit).

    Args:
        session: The caller's open session/transaction.
        kind: Registered handler name.
        payload: JSON-serialisable job data (ids, not whole objects).
        tenant_id: Tenant the handler should run in.
        run_at: Earliest run time (default: now).
        dedupe_key: If set, a second job with the same key is silently ignored.
        max_attempts: Attempts before the job is parked as ``dead``.
    """
    stmt = (
        insert(Job)
        .values(
            kind=kind,
            payload=payload,
            tenant_id=tenant_id,
            run_at=run_at or _now(),
            dedupe_key=dedupe_key,
            max_attempts=max_attempts,
            recipient=_recipient(payload),
        )
        # Same dedupe key already queued or processed: do nothing.
        .on_conflict_do_nothing(
            index_elements=["dedupe_key"], index_where=text("dedupe_key IS NOT NULL")
        )
    )
    await session.execute(stmt)


async def count_done(session: AsyncSession, kinds: Collection[str], since: datetime) -> int:
    """How many jobs of these kinds finished since then, for every tenant together."""
    query = select(func.count()).where(
        Job.kind.in_(kinds), Job.status == "done", Job.updated_at >= since
    )
    return int(await session.scalar(query) or 0)


async def drop_queued(session: AsyncSession, kind: str, payload: dict[str, Any]) -> None:
    """Delete the caller's jobs of ``kind`` that didn't start and hold this in their payload."""
    await session.execute(
        delete(Job).where(
            Job.kind == kind,
            Job.status == "queued",
            Job.tenant_id == current_tenant(),
            Job.payload.contains(payload),
        )
    )


async def relay_outbox(factory: async_sessionmaker[AsyncSession], batch: int = 100) -> int:
    """Turn unpublished outbox events into jobs for their subscribers.

    Runs in one transaction: jobs are created and events marked published
    together. ``SKIP LOCKED`` lets several relays run without double work.

    Returns:
        The number of events relayed.
    """
    async with factory() as session, session.begin():
        # Lock a batch of unpublished events that no other relay is handling.
        events = (
            (
                await session.execute(
                    select(OutboxEvent)
                    .where(OutboxEvent.published_at.is_(None))
                    .order_by(OutboxEvent.id)
                    .limit(batch)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )

        for event in events:
            # Fan out: one job per subscriber; the dedupe key makes re-relaying harmless.
            for kind in registry.subscribers(event.topic):
                await enqueue(
                    session,
                    kind,
                    {"event_id": str(event.id), "topic": event.topic, **event.payload},
                    tenant_id=event.tenant_id,
                    dedupe_key=f"{event.id}:{kind}",
                )
            event.published_at = _now()
            # The payload now lives in the jobs; drop it from the event so secrets
            # (e.g. one-time tokens) don't linger in the outbox table.
            event.payload = {"redacted": True}
        return len(events)


async def claim_jobs(factory: async_sessionmaker[AsyncSession], batch: int = 10) -> list[Job]:
    """Atomically claim up to ``batch`` due jobs for this worker.

    A job is due if it is queued and its ``run_at`` has passed, or if it is
    running but its lease expired (its worker crashed).
    """
    async with factory() as session, session.begin():
        now = _now()
        due = (
            select(Job.id)
            .where(
                ((Job.status == "queued") & (Job.run_at <= now))
                | ((Job.status == "running") & (Job.locked_until < now))
            )
            .order_by(Job.run_at)
            .limit(batch)
            .with_for_update(skip_locked=True)
        )
        # Mark the selected jobs running, take a lease and count the attempt.
        claimed = (
            (
                await session.execute(
                    update(Job)
                    .where(Job.id.in_(due.scalar_subquery()))
                    .values(status="running", locked_until=now + LEASE, attempts=Job.attempts + 1)
                    .returning(Job)
                )
            )
            .scalars()
            .all()
        )
        return list(claimed)


def _backoff(attempt: int) -> timedelta:
    """Exponential backoff with jitter: ~10s, 20s, 40s ... capped at 1 hour."""
    seconds = min(BACKOFF_BASE_SECONDS * 2 ** (attempt - 1), BACKOFF_MAX.total_seconds())
    return timedelta(seconds=seconds * random.uniform(0.8, 1.2))  # noqa: S311 (not crypto)


async def run_job(factory: async_sessionmaker[AsyncSession], job: Job) -> str:
    """Run one claimed job and record the outcome.

    The handler runs in its own transaction together with marking the job done,
    so a handler's database writes and "done" commit atomically.

    Returns:
        The job's new status: "done", "queued" (will retry, or the handler asked
        for a later time) or "dead".
    """
    func = registry.handler(job.kind)
    token = set_current_tenant(job.tenant_id) if job.tenant_id else None
    started = time.perf_counter()
    try:
        # Unknown kind: nothing can ever run it, so park it immediately.
        if func is None:
            raise LookupError(f"no handler registered for {job.kind!r}")

        async with factory() as session, session.begin():
            ctx = registry.JobContext(job.id, job.tenant_id, job.attempts, session)
            await func(ctx, job.payload)
            # Mark done and redact the payload: completed jobs keep no secrets at rest.
            await session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(status="done", locked_until=None, payload={"redacted": True})
            )
        log.info("job_done", job_id=str(job.id), kind=job.kind, attempt=job.attempts)
        JOBS.labels(job.kind, "done").inc()
        return "done"
    except registry.Later as later:
        # The handler chose another time: this run doesn't count as an attempt.
        async with factory() as session, session.begin():
            await session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(
                    status="queued",
                    locked_until=None,
                    run_at=later.run_at,
                    attempts=Job.attempts - 1,
                )
            )
        log.info("job_postponed", job_id=str(job.id), kind=job.kind, run_at=str(later.run_at))
        JOBS.labels(job.kind, "postponed").inc()
        return "queued"
    except Exception as exc:  # noqa: BLE001 (any failure is recorded and retried)
        # Retry later, or park as dead when attempts are exhausted or the kind is unknown.
        dead = isinstance(exc, LookupError) or job.attempts >= job.max_attempts
        status = "dead" if dead else "queued"
        async with factory() as session, session.begin():
            await session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(
                    status=status,
                    locked_until=None,
                    last_error=f"{type(exc).__name__}: {exc}"[:2000],
                    run_at=_now() + _backoff(job.attempts),
                )
            )
        log.warning("job_failed", job_id=str(job.id), kind=job.kind, status=status, error=str(exc))
        JOBS.labels(job.kind, status).inc()
        return status
    finally:
        JOB_DURATION.labels(job.kind).observe(time.perf_counter() - started)
        if token is not None:
            reset_current_tenant(token)
