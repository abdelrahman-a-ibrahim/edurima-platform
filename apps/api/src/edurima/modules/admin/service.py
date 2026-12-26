"""Public interface of the admin module: the audit log (#153).

Other modules call ``record`` inside the same transaction as the change they
audit, so an action and its audit entry are committed (or rolled back)
together. ``snapshot`` turns an ORM row's fields into JSON-safe values for the
before/after columns. ``list_entries`` feeds the admin audit page.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from ipaddress import ip_address
from typing import Any
from uuid import UUID

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.tenancy import current_tenant
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.deps import Principal, client_ip
from edurima.modules.auth.service import get_user_contact

# Target kinds that can appear in the log (the admin page translates them).
TARGET_TYPES = (
    "order",
    "coupon",
    "course",
    "cohort",
    "session",
    "lead",
    "video",
    "lesson",
    "series",
    "user",
    "community_space",
    "community_post",
    "community_comment",
    "exercise",
    "homework",
    "review",
    "instructor_profile",
    "instructor_application",
    "instructor_invitation",
    "game",
    "points",
    "organisation",
    "agreement",
    "project",
    "sales",
    "launch",
    "team_inbox",
    "transfer_settings",
    "email",
)

# Long texts (course descriptions) are cut to this many characters in the log:
# the entry shows that they changed without copying whole pages.
MAX_TEXT = 200


def _valid_ip(value: str) -> str | None:
    """The address if it is a real IPv4/IPv6 one, else None (the column is INET)."""
    try:
        return str(ip_address(value))
    except ValueError:
        return None


@dataclass(frozen=True)
class AuditRecord:
    """One audit entry as returned to callers (never the ORM object)."""

    id: UUID
    created_at: datetime
    actor_id: UUID
    actor_email: str
    action: str
    target_type: str
    target_id: UUID
    before: dict[str, Any]
    after: dict[str, Any]
    ip: str | None
    request_id: str | None


def snapshot(row: object, fields: Iterable[str]) -> dict[str, Any]:
    """JSON-safe values of ``fields`` on ``row`` (dates as ISO strings, UUIDs as text).

    Call it before changing the row for "before", and after for "after": ORM
    objects are updated in place, so a later read would show the new values.
    Strings longer than ``MAX_TEXT`` are shortened.
    """
    values = {f: jsonable_encoder(getattr(row, f, None)) for f in sorted(fields)}
    # Cut long strings so a description edit doesn't copy the whole text twice.
    return {
        f: v[:MAX_TEXT] + "…" if isinstance(v, str) and len(v) > MAX_TEXT else v
        for f, v in values.items()
    }


def changed(before: dict[str, Any], after: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Keep only the fields whose value differs between two snapshots.

    Use it when an update may touch more fields than the request named (a
    coupon switched to percent also clears its currency): snapshot every
    editable field on both sides, then log just the difference.
    """
    keys = [k for k in sorted(before.keys() | after.keys()) if before.get(k) != after.get(k)]
    return {k: before.get(k) for k in keys}, {k: after.get(k) for k in keys}


async def record(
    session: AsyncSession,
    request: Request,
    actor: Principal,
    *,
    action: str,
    target_type: str,
    target_id: UUID,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Append one audit entry in the caller's transaction.

    Args:
        session: The write session that also carries the audited change.
        request: The admin's HTTP request (client IP and request ID come from it).
        actor: The authenticated admin.
        action: Stable dotted name, e.g. ``order.mark_paid``.
        target_type: One of ``TARGET_TYPES``.
        target_id: Id of the changed record.
        before: Changed fields before the action (see ``snapshot``).
        after: The same fields after the action.
    """
    # Keep the admin's email as it was at the time (accounts can change later).
    contact = await get_user_contact(session, actor.user_id)
    ip = client_ip(request, request.app.state.settings)
    session.add(
        AuditEntry(
            tenant_id=current_tenant(),
            actor_id=actor.user_id,
            actor_email=contact.email if contact else "unknown",
            action=action,
            target_type=target_type,
            target_id=target_id,
            before=before or {},
            after=after or {},
            # "unknown" (no client address) is stored as NULL, not as a bad INET.
            ip=_valid_ip(ip),
            request_id=getattr(request.state, "request_id", None),
        )
    )
    await session.flush()


async def list_entries(
    session: AsyncSession,
    *,
    limit: int,
    before_id: UUID | None = None,
    target_type: str | None = None,
    target_id: UUID | None = None,
) -> list[AuditRecord]:
    """Newest entries first, in the current tenant.

    Pagination is keyset on the UUIDv7 id: pass the last id of a page as
    ``before_id`` to get the next (older) page.
    """
    # Base query: this tenant only, newest first.
    query = select(AuditEntry).where(AuditEntry.tenant_id == current_tenant())
    # Optional filters: older than a cursor, one kind of record, one record.
    if before_id is not None:
        query = query.where(AuditEntry.id < before_id)
    if target_type is not None:
        query = query.where(AuditEntry.target_type == target_type)
    if target_id is not None:
        query = query.where(AuditEntry.target_id == target_id)
    rows = await session.scalars(query.order_by(AuditEntry.id.desc()).limit(limit))
    return [
        AuditRecord(
            id=r.id,
            created_at=r.created_at,
            actor_id=r.actor_id,
            actor_email=r.actor_email,
            action=r.action,
            target_type=r.target_type,
            target_id=r.target_id,
            before=r.before,
            after=r.after,
            ip=str(r.ip) if r.ip is not None else None,
            request_id=r.request_id,
        )
        for r in rows
    ]
