# `core.queue`: outbox, job queue and worker

## Purpose
Reliable background work. Slow or failure-prone work (emails, reminders, granting access after payment, webhooks fan-out) never runs inside an HTTP request; it runs in the worker, with retries.

## Features
- **Transactional outbox** (`outbox.py`): `publish_event(session, topic, payload)` writes the event in the caller's transaction, so it exists if and only if the data change committed.
- **Relay** (`postgres.relay_outbox`): turns each event into one job per subscriber; safe to run concurrently (`SKIP LOCKED`) and repeatedly (dedupe keys).
- **Job queue** (`postgres.enqueue`, `claim_jobs`, `run_job`): PostgreSQL-backed, `SKIP LOCKED` claiming, 5-minute leases (crashed workers' jobs are picked up again), exponential backoff with jitter, `dead` after `max_attempts`, optional `dedupe_key`.
- **Registry** (`registry.py`): `@job_handler("kind")` and `subscribe("topic", "kind")`.
- **Another time** (`registry.Later`, #414): a handler raises `Later(run_at)` when it isn't the moment yet. The job goes back to the queue without using up an attempt. `jobs.count_done` tells a handler how many jobs of some kinds finished since a time, and `jobs.drop_queued` takes back jobs that didn't start.
- **Retention** (`retention.py`, #159): `core.purge_old_queue_rows` (hourly) deletes published events and `done`/`dead` jobs older than `RETENTION_QUEUE_DAYS`, because payloads can hold emails. `purge_queue_rows_for(session, email, user_id)` removes a deleted user's events and non-running jobs.
- **Metrics** (`metrics.py`, #118): job results and durations, periodic task runs and last success, and queue depth read from the database every 30 seconds. The worker serves them on `METRICS_PORT`. Add up `jobs_total` across replicas, but take the maximum of `queue_*`: every replica reports the same table.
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
- `jobs`: kind, payload, status (`queued`, `running`, `done`, `dead`), attempts, `run_at`, `locked_until`, `dedupe_key` (unique when set), `last_error`, `recipient` (the address in the payload's `email`, kept after the payload is dropped so that an admin sees what was sent, #488).

## Configuration
`RETENTION_QUEUE_DAYS` (default `30`) besides `DATABASE_URL`. `METRICS_PORT` (default `0`, off) serves the worker's Prometheus metrics. Worker replicas are set in the Helm chart (#58, #135).

## How to test
`uv run pytest tests/core/test_queue.py` (needs PostgreSQL).
