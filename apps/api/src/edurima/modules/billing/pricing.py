"""Server-side pricing and coupon validation (#98, #99).

The client only says *what* it wants to buy and which coupon to try; the price
is always computed here from the database. Never trust a client-sent amount.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import AppError
from edurima.core.tenancy import current_tenant
from edurima.modules.billing.models import Coupon, Order


class CouponError(AppError):
    """The coupon can't be used (the reason is in ``reason``)."""

    status_code = 422
    code = "invalid_coupon"
    title = "This coupon can't be used"


@dataclass(frozen=True)
class Quote:
    """Computed price of one item for one customer."""

    currency: str
    subtotal_minor: int
    # Paid before for courses of this series (#327).
    credit_minor: int
    discount_minor: int
    amount_minor: int
    coupon_id: UUID | None


async def _validate_coupon(
    session: AsyncSession, code: str, *, user_id: UUID, item_id: UUID, currency: str
) -> Coupon:
    """Return the usable coupon for ``code`` or raise ``CouponError`` with a reason."""
    now = datetime.now(UTC)
    # Row lock: concurrent checkouts with the same coupon take turns, so two
    # buyers can't both get its last use.
    coupon = await session.scalar(
        select(Coupon)
        .where(Coupon.tenant_id == current_tenant(), Coupon.code == code)
        .with_for_update()
    )
    # Each check has its own reason so the web app can show a precise message.
    if coupon is None or not coupon.is_active:
        raise CouponError(reason="not_found")
    if coupon.starts_at and coupon.starts_at > now:
        raise CouponError(reason="not_started")
    if coupon.expires_at and coupon.expires_at <= now:
        raise CouponError(reason="expired")
    # Uses = paid orders (used_count) + unpaid orders still holding it. Counting
    # only paid ones let more people book than max_uses, and the payment of the
    # extra order then failed the database limit after the student had paid.
    if coupon.max_uses is not None:
        held = await _orders_with_coupon(session, coupon.id, statuses=("pending",))
        if coupon.used_count + held >= coupon.max_uses:
            raise CouponError(reason="used_up")
    if coupon.applies_to_item_id and coupon.applies_to_item_id != item_id:
        raise CouponError(reason="not_applicable")
    if coupon.kind == "fixed" and coupon.currency != currency:
        raise CouponError(reason="wrong_currency")

    # Per-user limit counts this user's paid and unpaid orders that used the coupon.
    used_by_user = await _orders_with_coupon(
        session, coupon.id, statuses=("pending", "paid"), user_id=user_id
    )
    if used_by_user >= coupon.per_user_limit:
        raise CouponError(reason="already_used")
    return coupon


async def _orders_with_coupon(
    session: AsyncSession,
    coupon_id: UUID,
    *,
    statuses: tuple[str, ...],
    user_id: UUID | None = None,
) -> int:
    """Count orders in ``statuses`` that used the coupon (optionally one user's)."""
    query = (
        select(func.count())
        .select_from(Order)
        .where(Order.coupon_id == coupon_id, Order.status.in_(statuses))
    )
    if user_id is not None:
        query = query.where(Order.user_id == user_id)
    return (await session.scalar(query)) or 0


async def quote(
    session: AsyncSession,
    *,
    base_price_minor: int,
    currency: str,
    user_id: UUID,
    item_id: UUID,
    coupon_code: str | None,
    paid_before_minor: int = 0,
) -> Quote:
    """Compute the final price.

    First comes off what the student paid before for courses of the series, then
    the coupon on what is left. So 10% off means 10% of what they would pay now.
    """
    credit = min(paid_before_minor, base_price_minor)
    due = base_price_minor - credit
    if not coupon_code:
        return Quote(currency, base_price_minor, credit, 0, due, None)

    coupon = await _validate_coupon(
        session, coupon_code.strip(), user_id=user_id, item_id=item_id, currency=currency
    )
    # Percent discounts round down to whole minor units; never below zero.
    percent = coupon.kind == "percent"
    discount = due * coupon.value // 100 if percent else min(coupon.value, due)
    return Quote(currency, base_price_minor, credit, discount, due - discount, coupon.id)
