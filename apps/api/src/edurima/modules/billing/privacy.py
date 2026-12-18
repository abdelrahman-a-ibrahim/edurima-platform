"""Personal data held by ``billing`` (#159): the user's orders.

Orders are purchase records: tax and accounting law make us keep them, so
deleting an account leaves them in place (anonymised through the account).
There is an exporter but no eraser.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.billing.models import Order

ORDER_FIELDS = (
    "id",
    "item_type",
    "item_id",
    "currency",
    "subtotal_minor",
    "discount_minor",
    "amount_minor",
    "status",
    "provider",
    "provider_ref",
    "customer_reference",
    "created_at",
    "paid_at",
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
