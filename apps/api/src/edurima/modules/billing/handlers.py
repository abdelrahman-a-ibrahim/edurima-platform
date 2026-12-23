"""Billing background work: expire unpaid seat holds and report order counts."""

from prometheus_client import Gauge
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.registry import periodic_task
from edurima.modules.billing.service import count_orders, expire_stale_orders

# Read from the database every minute (#118): how many orders are in each state.
# "awaiting_review" are pending orders whose student already sent a transfer
# reference, so an admin has something to do.
ORDERS = Gauge("billing_orders", "Orders by status and payment provider", ["status", "provider"])
AWAITING_REVIEW = Gauge(
    "billing_orders_awaiting_review", "Pending orders with a payment reference to check"
)


@periodic_task("billing.expire_stale_orders", every_seconds=60)
async def expire_orders(session: AsyncSession) -> int:
    """Expire pending orders past their hold and release their seats."""
    return await expire_stale_orders(session)


@periodic_task("billing.sample_order_metrics", every_seconds=60)
async def sample_order_metrics(session: AsyncSession) -> int:
    """Refresh the order gauges; always returns 0 (nothing processed)."""
    counts, awaiting = await count_orders(session)
    # Clear first: a status nobody has any more must not keep its old number.
    ORDERS.clear()
    for (status, provider), count in counts.items():
        ORDERS.labels(status, provider).set(count)
    AWAITING_REVIEW.set(awaiting)
    return 0
