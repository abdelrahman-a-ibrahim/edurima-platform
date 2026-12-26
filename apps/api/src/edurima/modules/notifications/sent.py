"""Which emails went out, wait or failed, for the admin (#488).

Read from the job queue: it keeps finished jobs for ``RETENTION_QUEUE_DAYS`` and
drops their content once sent. Nothing here returns content or links, and the
error text stays in the worker's log.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.logging import get_logger
from edurima.core.queue.models import Job
from edurima.core.tenancy import current_tenant

log = get_logger(__name__)

PREFIX = "notifications.send_"
EmailState = Literal["sent", "waiting", "failed"]
_STATES: dict[str, EmailState] = {
    "done": "sent",
    "queued": "waiting",
    "running": "waiting",
    "dead": "failed",
}

# Emails with a link or a moment that passes, and how long they stay useful after they
# were written. Later the person asks for a new one, or there is nothing left to say.
LASTS = {
    "verification_email": timedelta(hours=48),
    "password_reset_email": timedelta(minutes=30),
    "own_email": timedelta(hours=48),
    "new_email": timedelta(hours=48),
    "session_reminder": timedelta(minutes=30),
    "waitlist_offer": timedelta(hours=6),
    "payment_reminder": timedelta(hours=6),
    "instapay_instructions": timedelta(hours=24),
}


@dataclass(frozen=True)
class SentEmail:
    """One email, without what it said."""

    id: UUID
    # The job's name without its prefix, for example "payment_receipt".
    kind: str
    # None for the team's own emails.
    recipient: str | None
    state: EmailState
    created_at: datetime
    # When it was sent, failed for good, or will be tried next.
    at: datetime
    can_retry: bool


def _is_email() -> ColumnElement[bool]:
    """Jobs of this academy that send an email."""
    return (Job.tenant_id == current_tenant()) & Job.kind.startswith(PREFIX, autoescape=True)


def _can_retry(job: Job, now: datetime) -> bool:
    """Whether sending it again makes sense."""
    lasts = LASTS.get(job.kind.removeprefix(PREFIX))
    return job.status == "dead" and (lasts is None or now < job.created_at + lasts)


def _out(job: Job, now: datetime) -> SentEmail:
    """What an admin sees of one job."""
    return SentEmail(
        id=job.id,
        kind=job.kind.removeprefix(PREFIX),
        recipient=job.recipient,
        state=_STATES[job.status],
        created_at=job.created_at,
        at=job.run_at if job.status == "queued" else job.updated_at,
        can_retry=_can_retry(job, now),
    )


async def list_to(session: AsyncSession, address: str | None, *, limit: int) -> list[SentEmail]:
    """The last emails to an address, newest first."""
    if not address:
        return []
    rows = await session.scalars(
        select(Job)
        .where(_is_email(), Job.recipient == address.lower())
        .order_by(Job.id.desc())
        .limit(limit)
    )
    now = datetime.now(UTC)
    return [_out(job, now) for job in rows]


async def list_failed(session: AsyncSession, *, limit: int) -> list[SentEmail]:
    """The emails that failed for good, to anybody, newest first."""
    rows = await session.scalars(
        select(Job).where(_is_email(), Job.status == "dead").order_by(Job.id.desc()).limit(limit)
    )
    now = datetime.now(UTC)
    return [_out(job, now) for job in rows]


async def count_failed(session: AsyncSession, since: datetime) -> int:
    """How many emails failed for good since then."""
    query = select(func.count()).where(_is_email(), Job.status == "dead", Job.updated_at >= since)
    return await session.scalar(query) or 0


async def retry(session: AsyncSession, ids: set[UUID]) -> list[SentEmail]:
    """Put failed emails back in the queue; returns the ones that go out again.

    Others are left alone: sent meanwhile, sent again by another admin, or too late.
    """
    jobs = await session.scalars(
        select(Job)
        .where(_is_email(), Job.id.in_(ids), Job.status == "dead")
        .order_by(Job.id)
        # Two admins at once: the second one finds nothing left to do.
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    now = datetime.now(UTC)
    again = []
    for job in jobs:
        if not _can_retry(job, now):
            continue
        job.status, job.attempts, job.run_at, job.last_error = "queued", 0, now, None
        await session.flush()
        again.append(_out(job, now))
    log.info("emails_sent_again", count=len(again))
    return again
