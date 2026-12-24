"""Applies what a payment provider says about a payment to its order (#102).

Runs in the worker, from the webhook or from the reconciliation job (#103).
Repeating it is harmless. When money arrived but the course can't be given, or
arrived twice, nobody is refunded automatically: it is logged, counted and
alerted (``PaymentNeedsAttention``), and a person decides.
"""

from typing import Any

from prometheus_client import Counter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError
from edurima.core.logging import get_logger
from edurima.core.tenancy import current_tenant
from edurima.modules.billing import service
from edurima.modules.billing.models import Order
from edurima.modules.billing.ports import PaymentResult

log = get_logger(__name__)

SETTLE_JOB = "billing.settle_payment"

PAYMENT_PROBLEMS = Counter(
    "billing_payment_problems_total",
    "Payments that need a person: money without a matching or open order",
    ["reason"],
)
# At zero from the start, or Prometheus misses the first one.
for _reason in ("unknown_order", "wrong_amount", "not_deliverable", "paid_twice", "reversed"):
    PAYMENT_PROBLEMS.labels(_reason)


def _problem(reason: str, result: PaymentResult, **details: Any) -> None:
    """Record a payment that a person has to look at."""
    PAYMENT_PROBLEMS.labels(reason).inc()
    log.error(
        "payment_needs_attention",
        reason=reason,
        provider_ref=result.provider_ref,
        payment_id=result.payment_id,
        amount_minor=result.amount_minor,
        currency=result.currency,
        **details,
    )


async def settle(session: AsyncSession, result: PaymentResult) -> bool:
    """Apply one payment result; returns True if it changed the order."""
    # Lock the order: the webhook and the reconciliation may report together.
    order = await session.scalar(
        select(Order)
        .where(
            Order.tenant_id == current_tenant(),
            Order.provider == result.provider,
            Order.provider_ref == result.provider_ref,
        )
        .with_for_update()
    )
    # A declined card changes nothing: the student can try again until the hold ends.
    if result.outcome == "declined":
        log.info("payment_declined", provider_ref=result.provider_ref, payment_id=result.payment_id)
        return False
    if order is None:
        _problem("unknown_order", result)
        return False
    # Refunded or cancelled in the provider's dashboard: whether a student with the
    # course keeps it is a person's decision. Without the course there is none.
    if result.outcome == "reversed":
        if order.status == "paid":
            _problem("reversed", result, order_id=str(order.id))
        return False

    if order.status == "paid":
        if order.provider_payment_id != result.payment_id:
            _problem("paid_twice", result, order_id=str(order.id))
        return False
    # Already reported to a person (below); the same news again adds nothing.
    if order.provider_payment_id == result.payment_id:
        return False
    # The amount must be exactly ours, whatever page it was paid on.
    if (result.amount_minor, result.currency) != (order.amount_minor, order.currency):
        order.provider_payment_id = result.payment_id
        _problem("wrong_amount", result, order_id=str(order.id), expected_minor=order.amount_minor)
        return False
    try:
        # A savepoint: if a group filled up after the hold ended, nothing is half done.
        async with session.begin_nested():
            changed = await service.mark_paid(
                session, order.id, provider_ref=result.provider_ref, payment_id=result.payment_id
            )
    except ConflictError as exc:
        # The savepoint undid everything; load the order again and keep the payment's id.
        await session.refresh(order)
        order.provider_payment_id = result.payment_id
        _problem("not_deliverable", result, order_id=str(order.id), error=exc.code)
        return False
    return changed
