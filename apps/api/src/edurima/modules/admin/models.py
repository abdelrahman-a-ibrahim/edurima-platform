"""Admin tables: the append-only audit log of sensitive admin actions (#153).

``audit_log`` rows are only ever inserted. A database trigger (migration 0007)
refuses every UPDATE, DELETE and TRUNCATE, so neither the app nor a bug in it
can rewrite history; only a database owner dropping the trigger could.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin


class AuditEntry(IdMixin, TenantMixin, Base):
    """One admin action: who did what to which record, when, from where.

    The actor is kept as a plain id plus an email snapshot (no foreign key), so
    the trail survives if the admin account is later removed. ``id`` is a
    UUIDv7, so ordering by id is ordering by time.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        # Newest-first listing per tenant (keyset pagination on id).
        Index("ix_audit_log_tenant_id_desc", "tenant_id", "id"),
        # "Everything that happened to this order / cohort / course".
        Index("ix_audit_log_target", "target_type", "target_id"),
        # "Everything this admin did".
        Index("ix_audit_log_actor", "actor_id"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Who: the admin's user id and email at the time of the action.
    actor_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True))
    actor_email: Mapped[str] = mapped_column(String(320))
    # What: a stable dotted action name, e.g. "order.mark_paid", "course.update".
    action: Mapped[str] = mapped_column(String(64))
    # Which record: its kind ("order", "course", ...) and id.
    target_type: Mapped[str] = mapped_column(String(32))
    target_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True))
    # The changed fields before and after (JSON-safe values); empty for pure events.
    before: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    after: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # From where: client IP (Cloudflare-aware) and the request ID that links to logs.
    ip: Mapped[str | None] = mapped_column(INET)
    request_id: Mapped[str | None] = mapped_column(String(128))
