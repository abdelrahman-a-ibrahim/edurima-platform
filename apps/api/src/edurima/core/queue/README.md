# `core.queue`: outbox, job queue and worker

## Purpose
Reliable background work. Slow or failure-prone work (emails, reminders, granting access after payment, webhooks fan-out) never runs inside an HTTP request; it runs in the worker, with retries.

## Features
- **Transactional outbox** (`outbox.py`): `publish_event(session, topic, payload)` writes the event in the caller's transaction, so it exists if and only if the data change committed.
- **Relay** (`postgres.relay_outbox`): turns each event into one job per subscriber; safe to run concurrently (`SKIP LOCKED`) and repeatedly (dedupe keys).
- **Job queue** (`postgres.enqueue`, `claim_jobs`, `run_job`): PostgreSQL-backed, `SKIP LOCKED` claiming, 5-minute leases (crashed workers' jobs are picked up again), exponential backoff with jitter, `dead` after `max_attempts`, optional `dedupe_key`.
- **Registry** (`registry.py`): `@job_handler("kind")` and `subscribe("topic", "kind")`.
- **Worker** (`edurima/worker.py`): `python -m edurima.worker`, graceful SIGTERM shutdown, scales horizontally.

## Public interface
```python
from edurima.core.queue.outbox import publish_event
from edurima.core.queue.registry import job_handler, subscribe, JobContext


@job_handler("notifications.send_receipt")
async def send_receipt(ctx: JobContext, payload: dict) -> None: ...  # must be idempotent


subscribe("order.paid", "notifications.send_receipt")
```
Business modules never import `postgres.py` directly.

## Connections
- Used by: every module that emits events or reacts to them; handler modules are registered in `edurima/handlers.py`.
- Depends on: PostgreSQL. To move to SQS or Kafka, implement the same four functions in a new adapter; business code is unchanged.

## Data
- `outbox_events`: topic, payload, `published_at` (partial index on unpublished rows).
- `jobs`: kind, payload, status (`queued`, `running`, `done`, `dead`), attempts, `run_at`, `locked_until`, `dedupe_key` (unique when set), `last_error`.

## Configuration
None beyond `DATABASE_URL`. Worker replicas are set in the Helm chart (#58, #135).

## How to test
`uv run pytest tests/core/test_queue.py` (needs PostgreSQL).
