"""Outbox relay and PostgreSQL job queue (#137, #138)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from prometheus_client import REGISTRY
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from edurima.core.ids import new_id
from edurima.core.queue import registry
from edurima.core.queue.metrics import sample_queue_metrics
from edurima.core.queue.models import Job, OutboxEvent
from edurima.core.queue.outbox import publish_event
from edurima.core.queue.periodic import PeriodicRunner
from edurima.core.queue.postgres import claim_jobs, drop_queued, enqueue, relay_outbox, run_job
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.core.tenants.models import Tenant
from tests.conftest import TEST_DATABASE_URL, requires_db

pytestmark = requires_db

# Payloads received by the test handlers, keyed by job kind.
received: dict[str, list[dict[str, Any]]] = {}


@registry.job_handler("test.record")
async def record(ctx: registry.JobContext, payload: dict[str, Any]) -> None:
    received.setdefault("test.record", []).append(payload)


@registry.job_handler("test.fail")
async def fail(ctx: registry.JobContext, payload: dict[str, Any]) -> None:
    raise RuntimeError("provider down")


TOMORROW = datetime.now(UTC) + timedelta(days=1)


@registry.job_handler("test.later")
async def later(ctx: registry.JobContext, payload: dict[str, Any]) -> None:
    raise registry.Later(TOMORROW)


registry.subscribe("test.something_happened", "test.record")


@pytest.fixture
async def factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Session factory on the test DB; queue tables are emptied before and after."""
    engine = create_async_engine(TEST_DATABASE_URL)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def clean() -> None:
        async with maker() as s, s.begin():
            await s.execute(delete(Job))
            await s.execute(delete(OutboxEvent))
            await s.execute(delete(Tenant).where(Tenant.slug.like("queue-test-%")))

    await clean()
    received.clear()
    yield maker
    await clean()
    await engine.dispose()


async def _tenant(maker: async_sessionmaker[AsyncSession]) -> UUID:
    tenant_id = new_id()
    async with maker() as s, s.begin():
        s.add(Tenant(id=tenant_id, name="Q", slug=f"queue-test-{tenant_id.hex[-8:]}", branding={}))
    return tenant_id


async def _count(maker: async_sessionmaker[AsyncSession], model: type[Any]) -> int:
    async with maker() as s:
        return int(await s.scalar(select(func.count()).select_from(model)) or 0)


async def test_committed_event_reaches_subscriber_exactly_once(factory) -> None:  # type: ignore[no-untyped-def]
    tenant = await _tenant(factory)
    # The event is written in the same transaction as the (imaginary) data change.
    async with factory() as s, s.begin():
        await publish_event(s, "test.something_happened", {"order_id": "o-1"}, tenant_id=tenant)

    # Relaying twice creates the subscriber's job only once.
    assert await relay_outbox(factory) == 1
    assert await relay_outbox(factory) == 0
    jobs = await claim_jobs(factory)
    assert [j.kind for j in jobs] == ["test.record"]

    # Running the job delivers the payload to the handler and marks it done.
    assert await run_job(factory, jobs[0]) == "done"
    assert received["test.record"][0]["order_id"] == "o-1"

    # Once used, payloads are redacted in both tables (no secrets at rest).
    async with factory() as s:
        assert (await s.scalar(select(Job))).payload == {"redacted": True}  # type: ignore[union-attr]
        assert (await s.scalar(select(OutboxEvent))).payload == {"redacted": True}  # type: ignore[union-attr]


async def test_rolled_back_transaction_publishes_nothing(factory) -> None:  # type: ignore[no-untyped-def]
    tenant = await _tenant(factory)
    with pytest.raises(RuntimeError):
        async with factory() as s, s.begin():
            await publish_event(s, "test.something_happened", {}, tenant_id=tenant)
            raise RuntimeError("the data change failed")
    assert await _count(factory, OutboxEvent) == 0


async def test_failed_job_is_retried_later_then_parked_dead(factory) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        await enqueue(s, "test.fail", {}, max_attempts=2)

    # First failure: back in the queue, scheduled in the future (not immediately claimable).
    job = (await claim_jobs(factory))[0]
    assert await run_job(factory, job) == "queued"
    assert await claim_jobs(factory) == []

    # Force it due again; the second failure exhausts max_attempts.
    async with factory() as s, s.begin():
        await s.execute(update(Job).values(run_at=datetime.now(UTC) - timedelta(seconds=1)))
    job = (await claim_jobs(factory))[0]
    assert await run_job(factory, job) == "dead"
    async with factory() as s:
        parked = await s.scalar(select(Job))
    assert parked is not None and parked.last_error == "RuntimeError: provider down"


async def test_unknown_job_kind_is_parked_immediately(factory) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        await enqueue(s, "test.nobody_handles_this", {})
    job = (await claim_jobs(factory))[0]
    assert await run_job(factory, job) == "dead"


async def test_a_handler_can_ask_for_another_time(factory) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        await enqueue(s, "test.later", {"keep": "me"}, max_attempts=1)
    [job] = await claim_jobs(factory)
    assert await run_job(factory, job) == "queued"
    assert await claim_jobs(factory) == []
    async with factory() as s:
        waiting = await s.scalar(select(Job))
    # Nothing failed: with a single attempt allowed, it still runs when its time comes.
    assert waiting is not None and waiting.run_at == TOMORROW
    assert (waiting.attempts, waiting.last_error, waiting.payload) == (0, None, {"keep": "me"})


async def test_only_waiting_jobs_of_the_tenant_are_dropped(factory) -> None:  # type: ignore[no-untyped-def]
    mine, other = await _tenant(factory), await _tenant(factory)
    async with factory() as s, s.begin():
        for tenant, number in ((mine, 1), (mine, 2), (other, 1)):
            await enqueue(s, "test.record", {"id": number, "x": "y"}, tenant_id=tenant)
        token = set_current_tenant(mine)
        await drop_queued(s, "test.record", {"id": 1})
        reset_current_tenant(token)
    async with factory() as s:
        left = {(j.tenant_id, j.payload["id"]) for j in await s.scalars(select(Job))}
    assert left == {(mine, 2), (other, 1)}


async def test_dedupe_key_prevents_duplicate_jobs(factory) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        await enqueue(s, "test.record", {}, dedupe_key="welcome-email:user-1")
        await enqueue(s, "test.record", {}, dedupe_key="welcome-email:user-1")
    assert await _count(factory, Job) == 1


async def test_concurrent_workers_never_claim_the_same_job(factory) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        for _ in range(20):
            await enqueue(s, "test.record", {})
    # Four workers claim at the same time; SKIP LOCKED splits the jobs between them.
    batches = await asyncio.gather(*(claim_jobs(factory, batch=10) for _ in range(4)))
    claimed = [job.id for batch in batches for job in batch]
    assert len(claimed) == 20
    assert len(set(claimed)) == 20


async def test_crashed_worker_job_is_reclaimed_after_lease(factory) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        await enqueue(s, "test.record", {})
    await claim_jobs(factory)  # claimed by a worker that then "crashes"
    assert await claim_jobs(factory) == []  # lease still valid
    async with factory() as s, s.begin():
        await s.execute(update(Job).values(locked_until=datetime.now(UTC) - timedelta(seconds=1)))
    assert len(await claim_jobs(factory)) == 1


# --- Metrics (#118) -------------------------------------------------------------------
def _sample(name: str, **labels: str) -> float:
    """Current value of a metric in the default registry (0 when never set)."""
    return REGISTRY.get_sample_value(name, labels) or 0.0


async def test_job_results_are_counted(factory) -> None:  # type: ignore[no-untyped-def]
    done = _sample("jobs_total", kind="test.record", result="done")
    dead = _sample("jobs_total", kind="test.fail", result="dead")
    async with factory() as s, s.begin():
        await enqueue(s, "test.record", {})
        await enqueue(s, "test.fail", {}, max_attempts=1)
    for job in await claim_jobs(factory):
        await run_job(factory, job)
    assert _sample("jobs_total", kind="test.record", result="done") == done + 1
    assert _sample("jobs_total", kind="test.fail", result="dead") == dead + 1


async def test_queue_gauges_show_what_is_waiting(factory) -> None:  # type: ignore[no-untyped-def]
    now = datetime.now(UTC)
    async with factory() as s, s.begin():
        # Due for 10 minutes, due now, and due tomorrow.
        await enqueue(s, "test.record", {}, run_at=now - timedelta(minutes=10))
        await enqueue(s, "test.record", {})
        await enqueue(s, "test.record", {}, run_at=now + timedelta(days=1))
        # Parked today, and parked long ago (no longer news).
        s.add(Job(kind="test.fail", payload={}, status="dead", run_at=now))
        old = Job(kind="test.fail", payload={}, status="dead", run_at=now)
        s.add(old)
        await s.flush()
        await s.execute(
            update(Job).where(Job.id == old.id).values(updated_at=now - timedelta(days=3))
        )
        await publish_event(s, "test.something_happened", {}, tenant_id=await _tenant(factory))
    async with factory() as s, s.begin():
        await sample_queue_metrics(s)
    assert _sample("queue_jobs", state="due") == 2
    assert _sample("queue_jobs", state="scheduled") == 1
    assert _sample("queue_jobs", state="dead_24h") == 1
    assert 595 < _sample("queue_oldest_due_age_seconds") < 660
    assert _sample("queue_outbox_unpublished") == 1


async def test_periodic_failures_do_not_count_as_success(factory) -> None:  # type: ignore[no-untyped-def]
    async def works(_: AsyncSession) -> int:
        return 0

    async def breaks(_: AsyncSession) -> int:
        raise RuntimeError("boom")

    tasks = [
        registry.PeriodicTask("t.ok", 1, works, per_tenant=False),
        registry.PeriodicTask("t.bad", 1, breaks, per_tenant=False),
    ]
    await PeriodicRunner(tasks, await _tenant(factory)).run_due(factory)
    last = "periodic_task_last_success_timestamp_seconds"
    assert _sample(last, task="t.ok") > 0
    assert _sample(last, task="t.bad") == 0
    assert _sample("periodic_task_runs_total", task="t.bad", result="error") == 1
