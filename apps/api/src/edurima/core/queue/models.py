"""Tables backing the outbox and the PostgreSQL job queue.

- ``outbox_events``: domain events written in the SAME transaction as the data
  change that caused them, so an event exists if and only if the change
  committed. A relay turns each event into jobs for its subscribers.
- ``jobs``: units of background work (send an email, grant access ...), claimed
  by workers with ``FOR UPDATE SKIP LOCKED`` so many workers never take the same
  job. Failed jobs are retried with backoff, then parked as ``dead``.

Both are infrastructure tables (not owned by a business module). ``tenant_id``
is kept so handlers run inside the right tenant context.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TimestampMixin
from edurima.core.db.types import one_of

JOB_STATUSES = ("queued", "running", "done", "dead")


class OutboxEvent(IdMixin, TimestampMixin, Base):
    """A domain event waiting to be relayed to its subscribers."""

    __tablename__ = "outbox_events"
    __table_args__ = (
        # The relay only scans unpublished events; keep that scan cheap.
        Index("ix_outbox_events_unpublished", "id", postgresql_where=text("published_at IS NULL")),
    )

    tenant_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT")
    )
    # Event name, e.g. "order.paid" or "user.registered".
    topic: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Job(IdMixin, TimestampMixin, Base):
    """One unit of background work for a registered handler."""

    __tablename__ = "jobs"
    __table_args__ = (
        one_of("status", JOB_STATUSES, "status"),
        # Workers pick the oldest due job: index exactly that query.
        Index("ix_jobs_due", "run_at", postgresql_where=text("status = 'queued'")),
        # Optional dedupe key: enqueueing the same logical job twice is a no-op.
        Index(
            "uq_jobs_dedupe_key",
            "dedupe_key",
            unique=True,
            postgresql_where=text("dedupe_key IS NOT NULL"),
        ),
        # An admin looks up the emails of one person (#488).
        Index(
            "ix_jobs_recipient",
            "tenant_id",
            "recipient",
            "id",
            postgresql_where=text("recipient IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT")
    )
    # Registered handler name, e.g. "notifications.send_email".
    kind: Mapped[str] = mapped_column(String(80), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=8)
    # Earliest time the job may run (used for scheduling and retry backoff).
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dedupe_key: Mapped[str | None] = mapped_column(String(160))
    last_error: Mapped[str | None] = mapped_column(Text)
    # The address an email goes to, in lower case. It outlives the payload, which is
    # dropped when the job is done, and goes with the job (see ``retention``).
    recipient: Mapped[str | None] = mapped_column(String(254))
    # Lease: a running job whose lease expired (crashed worker) is picked up again.
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
