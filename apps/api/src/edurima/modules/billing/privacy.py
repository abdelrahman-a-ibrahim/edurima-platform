"""Personal data held by ``billing`` (#159): the user's orders.

Orders are purchase records: tax and accounting law make us keep them, so
deleting an account leaves them in place (anonymised through the account).
The eraser removes only the payment screenshots, which show bank details (#152).
"""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.billing.models import Order, OrderItem, OrderRefund, RefundRequest
from edurima.modules.billing.proofs import forget_proofs

ORDER_FIELDS = (
    "id",
    "item_type",
    "item_id",
    "currency",
    "subtotal_minor",
    "credit_minor",
    "discount_minor",
    "amount_minor",
    "status",
    "provider",
    "provider_ref",
    "customer_reference",
    "created_at",
    "paid_at",
    "refunded_minor",
)


@personal_data_exporter("orders")
async def export_orders(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every order of the user, oldest first."""
    rows = await session.scalars(
        select(Order)
        .where(Order.tenant_id == current_tenant(), Order.user_id == user_id)
        .order_by(Order.created_at)
    )
    return rows_to_json(list(rows), ORDER_FIELDS)


@personal_data_exporter("order_items")
async def export_order_items(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """The courses inside the user's series orders (#326)."""
    rows = await session.scalars(
        select(OrderItem)
        .join(Order, Order.id == OrderItem.order_id)
        .where(OrderItem.tenant_id == current_tenant(), Order.user_id == user_id)
        .order_by(OrderItem.id)
    )
    return rows_to_json(list(rows), ("order_id", "position", "item_type", "item_id"))


@personal_data_exporter("order_refunds")
async def export_order_refunds(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Money given back for the user's orders (#421)."""
    rows = await session.scalars(
        select(OrderRefund)
        .join(Order, Order.id == OrderRefund.order_id)
        .where(OrderRefund.tenant_id == current_tenant(), Order.user_id == user_id)
        .order_by(OrderRefund.id)
    )
    return rows_to_json(
        list(rows), ("order_id", "amount_minor", "reason", "reference", "item_ids", "created_at")
    )


@personal_data_exporter("refund_requests")
async def export_refund_requests(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """What the user wrote to get money back, and our answers (#487)."""
    rows = await session.scalars(
        select(RefundRequest)
        .join(Order, Order.id == RefundRequest.order_id)
        .where(RefundRequest.tenant_id == current_tenant(), Order.user_id == user_id)
        .order_by(RefundRequest.id)
    )
    return rows_to_json(
        list(rows), ("order_id", "status", "reason", "answer", "created_at", "answered_at")
    )


@personal_data_eraser("refund_requests")
async def erase_refund_requests(session: AsyncSession, user_id: UUID) -> None:
    """Delete the requests: they are free text, and the refunds themselves stay."""
    theirs = select(Order.id).where(Order.tenant_id == current_tenant(), Order.user_id == user_id)
    await session.execute(
        delete(RefundRequest).where(
            RefundRequest.tenant_id == current_tenant(), RefundRequest.order_id.in_(theirs)
        )
    )


@personal_data_eraser("payment_proofs")
async def erase_payment_proofs(session: AsyncSession, user_id: UUID) -> None:
    """Delete the user's payment screenshots; the orders stay."""
    await forget_proofs(session, user_id=user_id)
