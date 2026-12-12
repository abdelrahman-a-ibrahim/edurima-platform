"""Billing background work: periodically expire unpaid seat holds."""

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.registry import periodic_task
from edurima.modules.billing.service import expire_stale_orders


@periodic_task("billing.expire_stale_orders", every_seconds=60)
async def expire_orders(session: AsyncSession) -> int:
    """Expire pending orders past their hold and release their seats."""
    return await expire_stale_orders(session)
