"""A student asks for their money back from the order's page (#487).

The request keeps what the policy said at that moment, so waiting for an answer
never costs the student their window. Nothing here gives money back: an admin
records the refund (``refunds.record_refund``, which answers the request) or
declines it with a reason.
"""

from datetime import UTC, datetime
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact
from edurima.modules.billing.models import Order, RefundRequest
from edurima.modules.billing.refund_policy import Verdict, verdict
from edurima.modules.billing.service import order_number

log = get_logger(__name__)

# The saved verdict is JSON; this reads it back with its types.
_VERDICT = TypeAdapter(Verdict)


def can_ask(order: Order) -> bool:
    """Whether there is money of this order to ask for."""
    return order.status == "paid" and order.amount_minor > order.refunded_minor


def policy_of(request: RefundRequest) -> Verdict:
    """What the policy said when the student asked."""
    return _VERDICT.validate_python(request.policy)


async def _lock_order(session: AsyncSession, order_id: UUID, user_id: UUID | None) -> Order:
    """The order, so that asking, answering and refunding come one after the other.

    Raises:
        NotFoundError: Unknown, or somebody else's order.
    """
    query = select(Order).where(Order.tenant_id == current_tenant(), Order.id == order_id)
    if user_id is not None:
        query = query.where(Order.user_id == user_id)
    order: Order | None = await session.scalar(
        query.with_for_update().execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFoundError("Order not found.")
    return order


async def latest(session: AsyncSession, order_id: UUID) -> RefundRequest | None:
    """The newest request of an order, whatever became of it."""
    found: RefundRequest | None = await session.scalar(
        select(RefundRequest)
        .where(RefundRequest.tenant_id == current_tenant(), RefundRequest.order_id == order_id)
        .order_by(RefundRequest.id.desc())
        .limit(1)
    )
    return found


async def _open(session: AsyncSession, order_id: UUID) -> RefundRequest:
    """The request that waits for an answer.

    Raises:
        ConflictError: ``request_closed``: there is none any more.
    """
    request = await latest(session, order_id)
    if request is None or request.status != "open":
        raise ConflictError("No open refund request.", reason="request_closed")
    return request


# --- The student -------------------------------------------------------------------------
async def ask(session: AsyncSession, user_id: UUID, order_id: UUID, reason: str) -> RefundRequest:
    """Ask for the money of a paid order back; a repeated click returns the open request.

    Raises:
        NotFoundError: Unknown, or somebody else's order.
        ConflictError: ``nothing_to_refund``: not paid, or all of it is back.
    """
    order = await _lock_order(session, order_id, user_id)
    before = await latest(session, order_id)
    if before is not None and before.status == "open":
        return before
    if not can_ask(order):
        raise ConflictError("Nothing to refund.", reason="nothing_to_refund")
    request = RefundRequest(
        tenant_id=current_tenant(),
        order_id=order.id,
        reason=reason,
        status="open",
        policy=_VERDICT.dump_python(await verdict(session, order), mode="json"),
    )
    session.add(request)
    await session.flush()
    log.info("refund_requested", order_id=str(order.id), request_id=str(request.id))
    return request


async def withdraw(session: AsyncSession, user_id: UUID, order_id: UUID) -> None:
    """The student changed their mind. Repeating it changes nothing.

    Raises:
        NotFoundError: Unknown, or somebody else's order.
    """
    await _lock_order(session, order_id, user_id)
    request = await latest(session, order_id)
    if request is not None and request.status == "open":
        request.status, request.answered_at = "withdrawn", datetime.now(UTC)
        await session.flush()


# --- The team ----------------------------------------------------------------------------
async def open_for(session: AsyncSession, order_ids: set[UUID]) -> dict[UUID, RefundRequest]:
    """The open requests of these orders, by order id."""
    if not order_ids:
        return {}
    rows = await session.scalars(
        select(RefundRequest).where(
            RefundRequest.tenant_id == current_tenant(),
            RefundRequest.order_id.in_(order_ids),
            RefundRequest.status == "open",
        )
    )
    return {row.order_id: row for row in rows}


async def list_open_orders(session: AsyncSession, *, limit: int) -> list[Order]:
    """Orders with an open request, the one that waits longest first."""
    rows = await session.scalars(
        select(Order)
        .join(RefundRequest, RefundRequest.order_id == Order.id)
        .where(Order.tenant_id == current_tenant(), RefundRequest.status == "open")
        .order_by(RefundRequest.id)
        .limit(limit)
    )
    return list(rows)


async def count_open(session: AsyncSession) -> int:
    """How many requests wait, for the team's morning email."""
    query = select(func.count()).where(
        RefundRequest.tenant_id == current_tenant(), RefundRequest.status == "open"
    )
    return await session.scalar(query) or 0


async def decline(session: AsyncSession, order_id: UUID, answer: str) -> RefundRequest:
    """Say no, with a reason that the student reads in an email and on the order's page.

    Raises:
        NotFoundError: Unknown order.
        ConflictError: ``request_closed``: answered or taken back meanwhile.
    """
    order = await _lock_order(session, order_id, None)
    request = await _open(session, order_id)
    request.status, request.answer = "declined", answer
    request.answered_at = datetime.now(UTC)
    await session.flush()
    contact = await get_user_contact(session, order.user_id)
    # A deleted account has no address any more.
    if contact is not None and contact.email:
        await enqueue_job(
            session,
            "notifications.send_refund_declined",
            {
                "email": contact.email,
                "name": contact.full_name,
                "locale": contact.locale,
                "order_id": str(order.id),
                "order_number": order_number(order.id),
                "answer": answer,
                "user_id": str(order.user_id),
            },
            tenant_id=current_tenant(),
            dedupe_key=f"refund-declined:{request.id}",
        )
    log.info("refund_request_declined", order_id=str(order.id), request_id=str(request.id))
    return request
