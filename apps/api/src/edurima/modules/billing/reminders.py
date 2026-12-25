"""One email before an unpaid order loses its place (#445). Internal to billing.

A periodic task looks for orders near their end. ``Order.reminded_at`` is written
in the same transaction as the email's job, so an order gets one reminder at most,
also when two workers run the task at the same time.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.billing import items
from edurima.modules.billing.models import Order
from edurima.modules.billing.service import item_payload, order_number, student_name


async def remind_unpaid(session: AsyncSession, before: timedelta, *, limit: int = 100) -> int:
    """Queue a reminder for the orders that expire within ``before``.

    Left alone:
    - orders with a transfer reference or a screenshot: we have to act, not the payer;
    - holds shorter than twice ``before``: the reminder would come right after the
      email that says how to pay.

    Returns:
        How many orders were handled.
    """
    now = datetime.now(UTC)
    # SKIP LOCKED: an order that is being paid right now needs no reminder.
    orders = list(
        await session.scalars(
            select(Order)
            .where(
                Order.tenant_id == current_tenant(),
                Order.status == "pending",
                Order.reminded_at.is_(None),
                Order.expires_at > now,
                Order.expires_at <= now + before,
                Order.expires_at - Order.created_at >= 2 * before,
                Order.customer_reference.is_(None),
                Order.proof_key.is_(None),
            )
            .order_by(Order.expires_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    contacts = await get_user_contacts(session, {o.user_id for o in orders})
    bought = await items.describe_orders(session, orders)
    for order in orders:
        order.reminded_at = now
        payer = contacts.get(order.user_id)
        if payer is None or order.expires_at is None:
            continue
        await enqueue_job(
            session,
            "notifications.send_payment_reminder",
            {
                "email": payer.email,
                "name": payer.full_name,
                "locale": payer.locale,
                "order_id": str(order.id),
                "order_number": order_number(order.id),
                **item_payload(order, bought.get(order.id), payer.locale),
                "amount_minor": order.amount_minor,
                "currency": order.currency,
                "expires_at": order.expires_at.isoformat(),
                "student": await student_name(session, order) or "",
                # Erasing the student finds this email too (#373).
                "user_id": str(order.learner_id),
            },
            tenant_id=current_tenant(),
            dedupe_key=f"payment-reminder:{order.id}",
        )
    return len(orders)
