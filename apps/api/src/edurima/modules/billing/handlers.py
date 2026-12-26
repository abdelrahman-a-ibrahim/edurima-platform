"""Billing background work: unpaid seat holds, payment proofs and order counts."""

from datetime import timedelta
from typing import Any
from uuid import UUID

from prometheus_client import Gauge
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.antivirus import create_scanner
from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler, periodic_task
from edurima.core.storage import create_storage
from edurima.modules.billing import proofs, reconciliation, reminders, settlement, transfers
from edurima.modules.billing.ports import PaymentResult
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


@periodic_task("billing.remind_unpaid_orders", every_seconds=300)
async def remind_unpaid_orders(session: AsyncSession) -> int:
    """Tell people whose unpaid order is about to expire, once (#445)."""
    hours = (await transfers.get_rules(session, get_settings())).reminder_hours
    return await reminders.remind_unpaid(session, timedelta(hours=hours)) if hours else 0


@periodic_task("billing.sample_order_metrics", every_seconds=60, per_tenant=False)
async def sample_order_metrics(session: AsyncSession) -> int:
    """Refresh the order gauges; always returns 0 (nothing processed)."""
    counts, awaiting = await count_orders(session)
    # Clear first: a status nobody has any more must not keep its old number.
    ORDERS.clear()
    for (status, provider), count in counts.items():
        ORDERS.labels(status, provider).set(count)
    AWAITING_REVIEW.set(awaiting)
    return 0


# --- Online payments (#102) ---------------------------------------------------------
@job_handler(settlement.SETTLE_JOB)
async def settle_payment(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Apply a payment result reported by the provider's webhook."""
    await settlement.settle(ctx.session, PaymentResult(**payload))


@periodic_task("billing.queue_payment_checks", every_seconds=300)
async def queue_payment_checks(session: AsyncSession) -> int:
    """Queue a question for each unpaid online order, in case its webhook was lost (#103)."""
    if not get_settings().paymob_enabled:
        return 0
    return await reconciliation.queue_checks(session)


@job_handler(reconciliation.CHECK_JOB)
async def check_payment(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Ask the provider about one order and apply the answer."""
    await reconciliation.check_payment(
        ctx.session,
        get_settings(),
        provider_name=payload["provider"],
        provider_ref=payload["provider_ref"],
    )


# --- Payment proofs (#152) ----------------------------------------------------------
@job_handler(proofs.SCAN_JOB)
async def scan_payment_proof(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Scan one uploaded screenshot (retried while the scanner is unavailable)."""
    settings = get_settings()
    await proofs.scan_proof(
        ctx.session,
        create_storage(settings),
        create_scanner(settings),
        settings,
        order_id=UUID(payload["order_id"]),
        key=payload["key"],
    )


@job_handler("billing.delete_payment_proof")
async def delete_payment_proof(_: JobContext, payload: dict[str, Any]) -> None:
    """Delete one screenshot from storage (harmless if it is already gone)."""
    await create_storage(get_settings()).delete(payload["key"])


@periodic_task("billing.purge_old_proofs", every_seconds=3600)
async def purge_old_proofs(session: AsyncSession) -> int:
    """Delete screenshots past their retention."""
    return await proofs.forget_proofs(session)
