"""Record money that was given back, and close the courses it was for (#421).

Nothing here moves money: an admin first returns it (an InstaPay transfer, or a
refund in the payment provider's dashboard) and then records it. One transaction
writes the refund, closes the chosen courses, frees their seats and queues the
email, so the money, the access and the seats can't disagree.

A series can be returned in part, as the refund policy says: the order stays paid
until every course in it is returned.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact
from edurima.modules.billing import items
from edurima.modules.billing.models import Order, OrderRefund, RefundRequest
from edurima.modules.billing.service import order_number, student_name
from edurima.modules.billing.state import check_transition

log = get_logger(__name__)


class RefundTooHighError(ConflictError):
    """More than what is left of the payment."""

    code = "refund_too_high"
    title = "This is more than what is left of the payment"


class NotRefundableError(ConflictError):
    """No money was confirmed for this order."""

    code = "not_refundable"
    title = "Only a paid order can be refunded"


@dataclass(frozen=True)
class Refund:
    """What the admin returned."""

    amount_minor: int
    reason: str
    # The transfer's reference at the bank or provider.
    reference: str | None
    # Groups and recorded courses of the order to close now.
    item_ids: frozenset[UUID]


async def of_orders(session: AsyncSession, order_ids: set[UUID]) -> dict[UUID, list[OrderRefund]]:
    """The refunds of several orders, oldest first."""
    found: dict[UUID, list[OrderRefund]] = defaultdict(list)
    if not order_ids:
        return found
    rows = await session.scalars(
        select(OrderRefund)
        .where(OrderRefund.tenant_id == current_tenant(), OrderRefund.order_id.in_(order_ids))
        .order_by(OrderRefund.id)
    )
    for row in rows:
        found[row.order_id].append(row)
    return found


def returned_items(refunds: list[OrderRefund]) -> set[UUID]:
    """The groups and recorded courses already closed by ``refunds``."""
    return {item_id for refund in refunds for item_id in refund.item_ids}


async def record_refund(
    session: AsyncSession, order_id: UUID, refund: Refund, *, idempotency_key: str
) -> tuple[Order, bool]:
    """Save a refund; returns the order and whether anything changed.

    Repeating it with the same key changes nothing.

    Raises:
        NotFoundError: No such order.
        NotRefundableError: The order was never paid.
        BadRequestError: An item is not in the order, or was returned before.
        RefundTooHighError: More than what is left of the payment.
    """
    # Lock the order: two admins, or two clicks, are handled one after the other.
    order = await session.scalar(
        select(Order)
        .where(Order.tenant_id == current_tenant(), Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFoundError("Order not found.")
    before = (await of_orders(session, {order.id}))[order.id]
    if any(row.idempotency_key == idempotency_key for row in before):
        return order, False
    # A returned order may still get the rest of its money back.
    if order.status not in ("paid", "refunded"):
        raise NotRefundableError(f"Order is {order.status}.")
    if refund.amount_minor > order.amount_minor - order.refunded_minor:
        raise RefundTooHighError()

    # Only courses of this order that are still open can be closed.
    lines = await items.contents(session, order)
    returned = returned_items(before)
    open_now = {line.item_id for line in lines} - returned
    if not refund.item_ids <= open_now:
        raise BadRequestError("A course is not open in this order.", reason="refund_item")

    session.add(
        OrderRefund(
            tenant_id=current_tenant(),
            order_id=order.id,
            amount_minor=refund.amount_minor,
            reason=refund.reason,
            reference=refund.reference,
            item_ids=sorted(refund.item_ids),
            idempotency_key=idempotency_key,
        )
    )
    order.refunded_minor += refund.amount_minor
    closing = [line for line in lines if line.item_id in refund.item_ids]
    await items.take_back(session, order, closing)
    # Everything returned: the order is over. Otherwise the student keeps the rest.
    if closing and refund.item_ids == open_now:
        check_transition(order.status, "refunded")
        order.status = "refunded"
    # The student asked for it: this is the answer (#487).
    await session.execute(
        update(RefundRequest)
        .where(
            RefundRequest.tenant_id == current_tenant(),
            RefundRequest.order_id == order.id,
            RefundRequest.status == "open",
        )
        .values(status="refunded", answered_at=datetime.now(UTC))
    )
    await session.flush()

    await _enqueue_email(session, order, refund, closing, idempotency_key)
    log.info(
        "order_refund_recorded",
        order_id=str(order.id),
        amount_minor=refund.amount_minor,
        closed=len(closing),
        status=order.status,
    )
    return order, True


async def _enqueue_email(
    session: AsyncSession, order: Order, refund: Refund, closing: list[items.Line], key: str
) -> None:
    """Tell the payer what came back and which courses closed."""
    contact = await get_user_contact(session, order.user_id)
    # A deleted account has no address any more; the refund is still recorded.
    if contact is None or not contact.email:
        return
    ar = contact.locale == "ar"
    closed = []
    for line in closing:
        if info := await items.describe(session, line):
            closed.append(
                {
                    "course_title": info.course_title_ar if ar else info.course_title_en,
                    "cohort_name": info.name_ar if ar else info.name_en,
                }
            )
    await enqueue_job(
        session,
        "notifications.send_refund",
        {
            "email": contact.email,
            "name": contact.full_name,
            "locale": contact.locale,
            "order_id": str(order.id),
            "order_number": order_number(order.id),
            "amount_minor": refund.amount_minor,
            "currency": order.currency,
            "reference": refund.reference or "",
            "closed": closed,
            "student": await student_name(session, order) or "",
            # Erasing the student finds this email too (#373).
            "user_id": str(order.learner_id),
        },
        tenant_id=current_tenant(),
        dedupe_key=f"refund:{order.id}:{key}",
    )
