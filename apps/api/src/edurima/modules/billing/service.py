"""Billing business logic: checkout, payment confirmation, expiry (#96-#100, #105, #107).

Flow for a cohort seat:

1. ``checkout``: price computed server-side, a seat is reserved (held), a
   pending order is created, and the provider says how to pay.
2. Payment arrives: a provider webhook (Paymob, #102) or an admin confirming an
   InstaPay transfer (#107) calls ``mark_paid``. In ONE transaction: the order
   becomes paid, the student is enrolled, the coupon use is counted and
   ``billing.order_paid`` is published (receipt email etc.).
3. Unpaid holds expire (``expire_stale_orders``) and their seats are released.

Every step is idempotent, so retries and double clicks are harmless.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.queue.outbox import publish_event
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact
from edurima.modules.billing.models import Coupon, Order
from edurima.modules.billing.ports import CheckoutRequest, CheckoutResult
from edurima.modules.billing.pricing import quote
from edurima.modules.billing.providers.registry import get_provider
from edurima.modules.billing.state import check_transition
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.service import (
    get_cohort,
    get_schedule,
    leave_waitlist,
    release_seat,
    reserve_seat,
)
from edurima.modules.learning.service import grant_cohort_access, has_cohort_access

log = get_logger(__name__)

# Shortest time a student gets to pay, even when booking is about to close.
MIN_HOLD = timedelta(minutes=30)


class AlreadyEnrolledError(ConflictError):
    """The student already has access to this cohort."""

    code = "already_enrolled"
    title = "You're already enrolled"


@dataclass(frozen=True)
class Buyer:
    """The logged-in student placing the order."""

    user_id: UUID
    email: str
    name: str


@dataclass(frozen=True)
class CheckoutOutcome:
    """The order and how to pay for it."""

    order: Order
    payment: CheckoutResult | None


def _now() -> datetime:
    return datetime.now(UTC)


def hold_until(now: datetime, hold_minutes: int, booking_closes_at: datetime | None) -> datetime:
    """When an unpaid seat is released: the provider's hold, but not past closing time.

    A buyer who books minutes before closing still gets ``MIN_HOLD`` to pay,
    which ends before the first lecture (booking closes an hour before it).
    """
    until = now + timedelta(minutes=hold_minutes)
    if booking_closes_at is None:
        return until
    return min(until, max(booking_closes_at, now + MIN_HOLD))


async def _pending_order_for(session: AsyncSession, user_id: UUID, item_id: UUID) -> Order | None:
    """Return the buyer's still-valid pending order for this item, if any."""
    order: Order | None = await session.scalar(
        select(Order).where(
            Order.tenant_id == current_tenant(),
            Order.user_id == user_id,
            Order.item_id == item_id,
            Order.status == "pending",
            Order.expires_at > _now(),
        )
    )
    return order


async def checkout(
    session: AsyncSession,
    settings: Settings,
    *,
    buyer: Buyer,
    cohort_id: UUID,
    currency: str,
    provider_name: str,
    coupon_code: str | None,
    idempotency_key: str,
) -> CheckoutOutcome:
    """Start buying a seat in a cohort.

    Raises:
        AlreadyEnrolledError, SoldOutError, BookingClosedError, CouponError, BadRequestError.
    """
    # 1. Same request retried (network glitch, double click): return the same order.
    existing = await session.scalar(
        select(Order).where(
            Order.tenant_id == current_tenant(),
            Order.user_id == buyer.user_id,
            Order.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        return CheckoutOutcome(existing, None)

    # 2. One seat per student: refuse if already enrolled, reuse a live pending order.
    if await has_cohort_access(session, buyer.user_id, cohort_id):
        raise AlreadyEnrolledError()
    pending = await _pending_order_for(session, buyer.user_id, cohort_id)
    if pending is not None:
        return CheckoutOutcome(pending, None)

    provider = get_provider(provider_name, settings)
    if currency not in provider.currencies:
        raise BadRequestError(
            "This payment method doesn't support that currency.", reason="unsupported_currency"
        )

    # 3. Price from the database: cohort override, else the course price.
    cohort = await get_cohort(session, cohort_id)
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    base = (
        (cohort.price_egp_minor if cohort.price_egp_minor is not None else course.price_egp_minor)
        if currency == "EGP"
        else (
            cohort.price_usd_minor if cohort.price_usd_minor is not None else course.price_usd_minor
        )
    )
    q = await quote(
        session,
        base_price_minor=base,
        currency=currency,
        user_id=buyer.user_id,
        item_id=cohort_id,
        coupon_code=coupon_code,
    )

    # 4. Hold a seat (refused when full or closed; a waitlist offer uses its held seat)
    #    and create the pending order.
    await reserve_seat(session, cohort_id, user_id=buyer.user_id)
    order = Order(
        tenant_id=current_tenant(),
        user_id=buyer.user_id,
        item_type="cohort",
        item_id=cohort_id,
        currency=currency,
        subtotal_minor=q.subtotal_minor,
        discount_minor=q.discount_minor,
        amount_minor=q.amount_minor,
        coupon_id=q.coupon_id,
        status="pending",
        provider=provider.name,
        idempotency_key=idempotency_key,
        expires_at=hold_until(_now(), provider.hold_minutes, cohort.booking_closes_at),
    )
    session.add(order)
    await session.flush()

    # 5. A fully discounted order needs no payment.
    if order.amount_minor == 0:
        await mark_paid(session, order.id, provider_ref=None, source="free")
        return CheckoutOutcome(order, None)

    # 6. Ask the provider how the student pays, and remember its reference.
    payment = await provider.create_checkout(
        CheckoutRequest(
            order.id,
            order.amount_minor,
            currency,
            buyer.email,
            buyer.name,
            f"{course.title_en}: {cohort.name_en}",
        )
    )
    order.provider_ref = payment.provider_ref
    if order.provider == "instapay":
        await _enqueue_instapay_email(session, order, buyer, payment.instructions or {})
    return CheckoutOutcome(order, payment)


@dataclass(frozen=True)
class ItemInfo:
    """Display details of what an order bought (a cohort and its course)."""

    slug: str
    name_en: str
    name_ar: str
    course_title_en: str
    course_title_ar: str
    # First day and time zone of the cohort, to tell groups apart in emails.
    starts_on: date
    timezone: str


async def describe_item(session: AsyncSession, order: Order) -> ItemInfo | None:
    """Return the cohort and course names for an order (None if the cohort is gone)."""
    try:
        cohort = await get_cohort(session, order.item_id)
    except NotFoundError:
        return None
    course = (await get_courses(session, {cohort.course_id})).get(cohort.course_id)
    if course is None:
        return None
    return ItemInfo(
        slug=cohort.slug,
        name_en=cohort.name_en,
        name_ar=cohort.name_ar,
        course_title_en=course.title_en,
        course_title_ar=course.title_ar,
        starts_on=cohort.starts_on,
        timezone=cohort.timezone,
    )


async def get_order(session: AsyncSession, order_id: UUID, *, user_id: UUID | None) -> Order:
    """Return an order of the current tenant; when ``user_id`` is given, only theirs.

    Raises:
        NotFoundError: Unknown id or another user's order (indistinguishable on purpose).
    """
    stmt = select(Order).where(Order.tenant_id == current_tenant(), Order.id == order_id)
    if user_id is not None:
        stmt = stmt.where(Order.user_id == user_id)
    order: Order | None = await session.scalar(stmt)
    if order is None:
        raise NotFoundError("Order not found.")
    return order


async def submit_payment_reference(
    session: AsyncSession, order_id: UUID, *, user_id: UUID, reference: str
) -> Order:
    """Record the student's transfer reference on their pending order."""
    order = await get_order(session, order_id, user_id=user_id)
    if order.status != "pending":
        raise ConflictError("This order is no longer waiting for payment.", reason=order.status)
    order.customer_reference = reference.strip()[:120]
    return order


async def mark_paid(
    session: AsyncSession, order_id: UUID, *, provider_ref: str | None, source: str = "paid"
) -> bool:
    """Confirm payment: order paid, seat kept, student enrolled, event published.

    Idempotent: returns False if the order was already paid.

    Raises:
        InvalidTransitionError: e.g. the order was refunded.
        SoldOutError: Payment arrived after the hold expired and the cohort filled up;
            the order stays expired and needs a refund.
    """
    # Lock the order so a webhook and an admin can't process it at the same time.
    order = await session.scalar(
        select(Order)
        .where(Order.tenant_id == current_tenant(), Order.id == order_id)
        .with_for_update()
    )
    if order is None:
        raise NotFoundError("Order not found.")
    if not check_transition(order.status, "paid"):
        return False

    # Late payment: the seat was released when the hold expired, so take it again.
    if order.status == "expired":
        await reserve_seat(session, order.item_id, user_id=order.user_id, ignore_closing_time=True)

    order.status = "paid"
    order.paid_at = _now()
    order.provider_ref = order.provider_ref or provider_ref
    await grant_cohort_access(
        session, user_id=order.user_id, cohort_id=order.item_id, source=source, order_id=order.id
    )
    # Enrolled now: off the waitlist (a seat held for them there goes to the next person).
    await leave_waitlist(session, order.item_id, order.user_id)
    # Count the coupon use now that it was actually used. A payment that arrives
    # after its hold expired may find the coupon used up by others meanwhile: the
    # student paid the discounted price, so keep the order and only log it (the
    # database refuses used_count above max_uses, and failing here would leave a
    # paying student without a seat).
    if order.coupon_id is not None:
        counted = await session.execute(
            update(Coupon)
            .where(
                Coupon.id == order.coupon_id,
                or_(Coupon.max_uses.is_(None), Coupon.used_count < Coupon.max_uses),
            )
            .values(used_count=Coupon.used_count + 1)
        )
        if counted.rowcount == 0:  # type: ignore[attr-defined]
            log.warning("coupon_over_limit_late_payment", order_id=str(order.id))
    await publish_event(
        session,
        "billing.order_paid",
        {
            "order_id": str(order.id),
            "user_id": str(order.user_id),
            "item_type": order.item_type,
            "item_id": str(order.item_id),
            "amount_minor": order.amount_minor,
            "currency": order.currency,
        },
    )
    await _enqueue_receipt(session, order)
    log.info("order_paid", order_id=str(order.id), provider=order.provider)
    return True


def order_number(order_id: UUID) -> str:
    """Short order number shown to students and support (last 8 hex digits)."""
    return order_id.hex[-8:].upper()


async def _enqueue_receipt(session: AsyncSession, order: Order) -> None:
    """Queue the "payment confirmed" receipt email in the same transaction (#114).

    Enqueued here rather than from the ``billing.order_paid`` event because the
    email needs the buyer's contact and the cohort's names, which billing can
    look up. The dedupe key guarantees one receipt per order, even if the
    payment is confirmed twice.
    """
    contact = await get_user_contact(session, order.user_id)
    item = await describe_item(session, order)
    if contact is None:
        return
    ar = contact.locale == "ar"
    cohort = await get_cohort(session, order.item_id)
    schedule = [
        {"title_en": lec.title_en, "title_ar": lec.title_ar, "starts_at": lec.starts_at.isoformat()}
        for lec in await get_schedule(session, order.item_id)
        if lec.status != "cancelled"
    ]
    await enqueue_job(
        session,
        "notifications.send_payment_receipt",
        {
            "email": contact.email,
            "name": contact.full_name,
            "locale": contact.locale,
            "order_number": order_number(order.id),
            "course_title": (item.course_title_ar if ar else item.course_title_en) if item else "",
            "cohort_name": (item.name_ar if ar else item.name_en) if item else "",
            "cohort_starts_on": item.starts_on.isoformat() if item else "",
            "amount_minor": order.amount_minor,
            "currency": order.currency,
            "paid_at": (order.paid_at or _now()).isoformat(),
            "timezone": cohort.timezone,
            "schedule": schedule,
        },
        tenant_id=current_tenant(),
        dedupe_key=f"receipt:{order.id}",
    )


async def _enqueue_instapay_email(
    session: AsyncSession, order: Order, buyer: "Buyer", instructions: dict[str, Any]
) -> None:
    """Queue the "how to pay" email for a new InstaPay order (#110).

    The student keeps the instructions even if they close the page; the
    dedupe key sends it once per order.
    """
    contact = await get_user_contact(session, buyer.user_id)
    item = await describe_item(session, order)
    if contact is None or order.expires_at is None:
        return
    ar = contact.locale == "ar"
    await enqueue_job(
        session,
        "notifications.send_instapay_instructions",
        {
            "email": contact.email,
            "name": contact.full_name,
            "locale": contact.locale,
            "order_id": str(order.id),
            "order_number": order_number(order.id),
            "course_title": (item.course_title_ar if ar else item.course_title_en) if item else "",
            "cohort_name": (item.name_ar if ar else item.name_en) if item else "",
            "cohort_starts_on": item.starts_on.isoformat() if item else "",
            "pay_to": instructions.get("pay_to", ""),
            "amount_minor": order.amount_minor,
            "currency": order.currency,
            "reference_code": order.provider_ref or "",
            "expires_at": order.expires_at.isoformat(),
            "timezone": item.timezone if item else "Africa/Cairo",
        },
        tenant_id=current_tenant(),
        dedupe_key=f"instapay:{order.id}",
    )


async def describe_items(session: AsyncSession, orders: list[Order]) -> dict[UUID, ItemInfo]:
    """Describe the items of many orders (one lookup per distinct cohort), keyed by item id."""
    out: dict[UUID, ItemInfo] = {}
    for order in orders:
        if order.item_id not in out:
            info = await describe_item(session, order)
            if info is not None:
                out[order.item_id] = info
    return out


async def count_orders(session: AsyncSession) -> tuple[dict[tuple[str, str], int], int]:
    """Order counts for the dashboards (#118).

    Returns:
        Counts keyed by (status, provider), and how many pending orders already
        carry a payment reference that an admin should check.
    """
    rows = await session.execute(
        select(Order.status, Order.provider, func.count(), func.count(Order.customer_reference))
        .where(Order.tenant_id == current_tenant())
        .group_by(Order.status, Order.provider)
    )
    counts: dict[tuple[str, str], int] = {}
    awaiting = 0
    for status, provider, total, with_reference in rows:
        counts[status, provider] = total
        if status == "pending":
            awaiting += with_reference
    return counts, awaiting


async def expire_stale_orders(session: AsyncSession, *, limit: int = 200) -> int:
    """Expire pending orders whose hold has passed and release their seats.

    Returns:
        How many orders were expired.
    """
    # SKIP LOCKED: never wait on an order a webhook or admin is processing right now.
    stale = (
        await session.scalars(
            select(Order)
            .where(
                Order.tenant_id == current_tenant(),
                Order.status == "pending",
                Order.expires_at <= _now(),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()
    for order in stale:
        order.status = "expired"
        await release_seat(session, order.item_id)
    return len(stale)
