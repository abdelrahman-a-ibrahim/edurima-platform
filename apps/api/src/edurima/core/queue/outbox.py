"""Publishing domain events through the transactional outbox.

Call ``publish_event`` inside the same session that changes the data. If the
transaction commits, the event is guaranteed to be delivered (at least once)
to every subscriber; if it rolls back, the event never existed.
"""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.models import OutboxEvent
from edurima.core.tenancy import current_tenant


async def publish_event(
    session: AsyncSession,
    topic: str,
    payload: dict[str, Any],
    *,
    tenant_id: UUID | None = None,
) -> OutboxEvent:
    """Record ``topic`` with ``payload`` in the caller's transaction.

    Args:
        session: The session that is changing the related data.
        topic: Event name, e.g. "order.paid".
        payload: JSON-serialisable data (ids and small values only).
        tenant_id: Owning tenant; defaults to the current request's tenant.

    Returns:
        The pending outbox event (flushed, not yet relayed).
    """
    event = OutboxEvent(topic=topic, payload=payload, tenant_id=tenant_id or current_tenant())
    session.add(event)
    await session.flush()
    return event
