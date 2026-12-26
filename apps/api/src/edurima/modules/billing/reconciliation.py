"""Finds payments whose webhook never arrived (#103).

A webhook can be lost: our API was down, or the network failed. So every five
minutes we look for online orders that are still unpaid, and ask the provider
about each one in a job of its own. The answer goes through the same
``settlement.settle`` as the webhook, so asking twice is harmless.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.billing.models import Order
from edurima.modules.billing.providers.registry import get_provider
from edurima.modules.billing.settlement import settle

log = get_logger(__name__)

CHECK_JOB = "billing.check_payment"

# Give the webhook this long before asking.
FIRST_CHECK = timedelta(minutes=15)
# Fresh orders are asked about often, so a paid one is settled within 30 minutes.
FRESH = timedelta(hours=2)
FRESH_EVERY = timedelta(minutes=10)
LATER_EVERY = timedelta(hours=2)
# After this the student never paid.
GIVE_UP = timedelta(days=2)


async def queue_checks(session: AsyncSession, *, limit: int = 100) -> int:
    """Queue one question per unpaid online order that is due; returns how many."""
    now = datetime.now(UTC)
    due = (
        await session.scalars(
            select(Order)
            .where(
                Order.tenant_id == current_tenant(),
                Order.provider == "paymob",
                # Expired too: the hold is short, and money may have arrived in time.
                Order.status.in_(("pending", "expired")),
                # The student opened the payment page.
                Order.provider_ref.is_not(None),
                # A payment a person already has to look at needs no more questions.
                Order.provider_payment_id.is_(None),
                Order.created_at <= now - FIRST_CHECK,
                Order.created_at > now - GIVE_UP,
                or_(
                    Order.provider_checked_at.is_(None),
                    and_(
                        Order.created_at > now - FRESH,
                        Order.provider_checked_at <= now - FRESH_EVERY,
                    ),
                    Order.provider_checked_at <= now - LATER_EVERY,
                ),
            )
            .order_by(Order.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()
    for order in due:
        order.provider_checked_at = now
        await enqueue_job(
            session,
            CHECK_JOB,
            {"provider": order.provider, "provider_ref": order.provider_ref},
            tenant_id=current_tenant(),
            # A provider that stays down, or a wrong key, ends as JobsGivenUp.
            max_attempts=3,
        )
    return len(due)


async def check_payment(
    session: AsyncSession, settings: Settings, *, provider_name: str, provider_ref: str
) -> bool:
    """Ask the provider about one order and apply the answer; True if the order changed.

    Raises:
        PaymentProviderError: The provider can't be asked right now (the job is retried).
    """
    provider = await get_provider(session, provider_name, settings)
    result = await provider.find_payment(provider_ref)
    # Nobody tried to pay, or the bank has not answered yet.
    if result is None:
        return False
    changed = await settle(session, result)
    if changed:
        log.warning("payment_webhook_was_lost", provider_ref=provider_ref)
    return changed
