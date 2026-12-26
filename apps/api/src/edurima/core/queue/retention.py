"""Retention for the queue tables (#159): old events and jobs hold personal data.

Event and job payloads carry the recipient's email and name (to send mail),
so they are not kept longer than needed:

- ``purge_old_queue_rows`` (periodic): delete published events and finished
  jobs (``done`` or ``dead``) older than ``RETENTION_QUEUE_DAYS``.
- ``purge_queue_rows_for(email, user_id)``: when an account is deleted, drop
  every event and every not-running job that names the person at once.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.models import Job, OutboxEvent
from edurima.core.queue.registry import periodic_task


@periodic_task("core.purge_old_queue_rows", every_seconds=3600, per_tenant=False)
async def purge_old_queue_rows(session: AsyncSession) -> int:
    """Delete published events and finished jobs past the retention window."""
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().retention_queue_days)
    events = await session.execute(
        delete(OutboxEvent).where(
            OutboxEvent.published_at.is_not(None), OutboxEvent.published_at < cutoff
        )
    )
    jobs = await session.execute(
        delete(Job).where(Job.status.in_(("done", "dead")), Job.updated_at < cutoff)
    )
    return int(events.rowcount or 0) + int(jobs.rowcount or 0)  # type: ignore[attr-defined]


async def purge_queue_rows_for(session: AsyncSession, email: str | None, user_id: UUID) -> None:
    """Delete events and not-running jobs whose payload names this person.

    A running job is left alone (a worker holds it); it finishes and is purged
    by the periodic task later.
    """
    # Payload keys used across modules for the person: "email" and "user_id".
    # A child's account has no email of its own (#373); NULL matches nothing.
    email = email.lower() if email else None
    names_person = or_(
        func.lower(OutboxEvent.payload["email"].astext) == email,
        OutboxEvent.payload["user_id"].astext == str(user_id),
    )
    await session.execute(delete(OutboxEvent).where(names_person))
    await session.execute(
        delete(Job).where(
            Job.status != "running",
            or_(
                func.lower(Job.payload["email"].astext) == email,
                # Sent emails: only the address is left (#488).
                Job.recipient == email,
                Job.payload["user_id"].astext == str(user_id),
            ),
        )
    )
