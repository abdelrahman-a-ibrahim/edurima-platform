"""Billing business logic: checkout, payment confirmation, expiry (#96-#100, #105, #107).

Flow for a cohort seat (recorded courses are the same without seats, #30; a series
holds a seat in every chosen group, #326):

1. ``checkout``: price computed server-side, a seat is reserved (held), a
   pending order is created, and the provider says how to pay.
2. Payment arrives: a provider webhook (Paymob, #102) or an admin confirming an
   InstaPay transfer (#107) calls ``mark_paid``. In ONE transaction: the order
   becomes paid, the student is enrolled, the coupon use is counted and
   ``billing.order_paid`` is published (receipt email etc.).
3. Unpaid holds expire (``expire_stale_orders``) and their seats are released. The
   student can end one earlier (``cancel_order``), e.g. to pay in another way.

Every step is idempotent, so retries and double clicks are harmless.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import AppError, BadRequestError, ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.queue.outbox import publish_event
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import get_child
from edurima.modules.auth.service import get_user_contact
from edurima.modules.billing import items
from edurima.modules.billing.models import Coupon, Order
from edurima.modules.billing.ports import CheckoutRequest, CheckoutResult, PaymentProviderError
from edurima.modules.billing.pricing import quote
from edurima.modules.billing.providers.registry import get_provider
from edurima.modules.billing.state import check_transition
from edurima.modules.family.places import student_for
from edurima.modules.notifications.team import get_locale

log = get_logger(__name__)

# Shortest time a student gets to pay, even when booking is about to close.
MIN_HOLD = timedelta(minutes=30)


class AlreadyEnrolledError(ConflictError):
    """The student already has access to this cohort or course."""

    code = "already_enrolled"
    title = "You're already enrolled"


class UnpaidOrderError(ConflictError):
    """Another unpaid order of the student already contains this course (#326)."""

    code = "unpaid_order"
    title = "You have an unpaid order for this course"


class PriceChangedError(ConflictError):
    """The price is no longer the one the student saw (#485)."""

    code = "price_changed"
    title = "The price has changed"


class PaymentStartedError(ConflictError):
    """The student may have paid already, so the order can't be cancelled by them."""

    code = "payment_started"
    title = "This order can't be cancelled any more"


class PaymentUnavailableError(AppError):
    """The payment gateway can't be reached; the order stays and can be retried (#101)."""

    status_code = 503
    code = "payment_unavailable"
    title = "The payment page can't be opened right now"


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


def _for_student(student_id: UUID) -> ColumnElement[bool]:
    """Orders whose course goes to this student, whoever pays (see ``Order.learner_id``)."""
    return func.coalesce(Order.student_id, Order.user_id) == student_id


async def _pending_order_for(
    session: AsyncSession, student_id: UUID, item_id: UUID
) -> Order | None:
    """Return the student's still-valid pending order for this item, if any."""
    order: Order | None = await session.scalar(
        select(Order).where(
            Order.tenant_id == current_tenant(),
            _for_student(student_id),
            Order.item_id == item_id,
            Order.status == "pending",
            Order.expires_at > _now(),
        )
    )
    return order


async def _refuse_overlap(
    session: AsyncSession, student_id: UUID, item_type: str, lines: list[items.Line]
) -> None:
    """Stop a student from holding, and then paying for, the same course twice.

    Without this, a pending order for one course and one for its series could
    both be paid, even when each is for another group of that course. Two groups
    of one course, both bought alone, are allowed: nobody does that by accident.
    """
    pending = list(
        await session.scalars(
            select(Order).where(
                Order.tenant_id == current_tenant(),
                _for_student(student_id),
                Order.status == "pending",
                Order.expires_at > _now(),
            )
        )
    )
    wanted = await items.course_ids(session, lines)
    for order in pending:
        if "series" not in (item_type, order.item_type):
            continue
        if wanted & await items.course_ids(session, await items.contents(session, order)):
            raise UnpaidOrderError(order_id=str(order.id))


async def checkout(
    session: AsyncSession,
    settings: Settings,
    *,
    buyer: Buyer,
    item_type: str,
    item_id: UUID,
    cohort_ids: set[UUID] | None = None,
    student_id: UUID | None = None,
    currency: str,
    provider_name: str,
    coupon_code: str | None,
    seen_minor: int | None = None,
    idempotency_key: str,
) -> CheckoutOutcome:
    """Start buying a seat in a cohort, a recorded course or a full series.

    ``cohort_ids`` are the groups chosen for the live courses of a series.
    ``student_id`` is the buyer's child who gets the course (#374).
    ``seen_minor`` is the price their page showed; it is only compared (#485).

    Raises:
        AlreadyEnrolledError, UnpaidOrderError, SoldOutError, BookingClosedError, CouponError,
        NotEligibleError, PriceChangedError, BadRequestError, NotFoundError.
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

    # 2. Bought once: refuse if already enrolled, reuse a live pending order.
    #    Every course in the order must be one this student may take.
    learner = student_id or buyer.user_id
    if learner != buyer.user_id:
        # Before anything about the student is said: is it the buyer's child?
        await get_child(session, buyer.user_id, learner, lock=False)
    lines = await items.plan(session, item_type, item_id, learner, cohort_ids or set())
    if not lines:
        raise AlreadyEnrolledError()
    for course_id, starts_on in (await items.starts_on(session, lines)).items():
        await student_for(
            session,
            settings,
            caller_id=buyer.user_id,
            student_id=learner,
            course_id=course_id,
            starts_on=starts_on,
        )
    pending = await _pending_order_for(session, learner, item_id)
    if pending is not None:
        # The student and their guardian may both start: one of them is enough.
        if pending.user_id != buyer.user_id:
            raise UnpaidOrderError()
        return CheckoutOutcome(pending, None)
    await _refuse_overlap(session, learner, item_type, lines)

    provider = await get_provider(session, provider_name, settings)
    if currency not in provider.currencies:
        raise BadRequestError(
            "This payment method doesn't support that currency.", reason="unsupported_currency"
        )

    # 3. Price from the database, never from the request.
    item = await items.load(session, item_type, item_id, lines)
    base = item.price_egp_minor if currency == "EGP" else item.price_usd_minor
    # The page was open while an early price ended, or an admin changed the price.
    if seen_minor is not None and seen_minor != base:
        raise PriceChangedError()
    q = await quote(
        session,
        base_price_minor=base,
        currency=currency,
        user_id=buyer.user_id,
        item_id=item_id,
        coupon_code=coupon_code,
        paid_before_minor=(
            await items.paid_before(session, item_id, buyer.user_id, currency)
            if item_type == "series"
            else 0
        ),
    )

    # 4. Hold the seats (refused when a group is full or closed; a waitlist offer uses its
    #    held seat; recorded courses have no seats) and create the pending order.
    #    One transaction: if one group of a series is full, no seat stays held.
    await items.reserve(session, lines, learner)
    order = Order(
        tenant_id=current_tenant(),
        user_id=buyer.user_id,
        student_id=learner if learner != buyer.user_id else None,
        item_type=item_type,
        item_id=item_id,
        currency=currency,
        subtotal_minor=q.subtotal_minor,
        credit_minor=q.credit_minor,
        discount_minor=q.discount_minor,
        amount_minor=q.amount_minor,
        coupon_id=q.coupon_id,
        status="pending",
        provider=provider.name,
        idempotency_key=idempotency_key,
        expires_at=hold_until(_now(), provider.hold_minutes, item.closes_at),
    )
    session.add(order)
    await session.flush()
    if item_type == "series":
        await items.remember(session, order, lines)

    # 5. A fully discounted order needs no payment.
    if order.amount_minor == 0:
        await mark_paid(session, order.id, provider_ref=None, source="free")
        return CheckoutOutcome(order, None)

    # 6. A hosted payment starts in ``start_payment``, once this order is saved.
    if provider.hosted:
        return CheckoutOutcome(order, None)

    # 7. Ask the provider how the student pays, and remember its reference.
    payment = await provider.create_checkout(
        CheckoutRequest(
            order.id,
            order.amount_minor,
            currency,
            buyer.email,
            buyer.name,
            item.label,
        )
    )
    order.provider_ref = payment.provider_ref
    if order.provider == "instapay":
        await _enqueue_instapay_email(session, order, buyer, payment.instructions or {})
    return CheckoutOutcome(order, payment)


async def start_payment(
    session: AsyncSession, settings: Settings, order_id: UUID, *, user_id: UUID, locale: str
) -> str:
    """Address of the page where the student pays their pending order (Paymob, #101).

    The first call creates the payment at the provider, later calls return the
    same page, so an order can't be paid twice through two pages.

    Raises:
        NotFoundError: Not the caller's order.
        ConflictError: The order isn't waiting for a payment any more.
        BadRequestError: The order isn't paid on a provider's page.
        PaymentUnavailableError: The provider can't be used right now.
    """
    order = await get_order(session, order_id, user_id=user_id)
    if order.status != "pending" or (order.expires_at is not None and order.expires_at <= _now()):
        raise ConflictError("This order is no longer waiting for payment.", reason=order.status)
    if order.checkout_url is not None:
        return order.checkout_url
    provider = await get_provider(session, order.provider, settings)
    if not provider.hosted:
        raise BadRequestError("This order isn't paid online.", reason="not_hosted")

    contact = await get_user_contact(session, user_id)
    if contact is None:
        raise NotFoundError("Order not found.")
    item = (await items.describe_orders(session, [order])).get(order.id)
    try:
        payment = await provider.create_checkout(
            CheckoutRequest(
                order.id,
                order.amount_minor,
                order.currency,
                contact.email,
                contact.full_name,
                item.course_title_en if item else order_number(order.id),
                customer_phone=contact.phone,
                return_url=f"{settings.web_base_url}/{locale}/orders/{order.id}",
            )
        )
    except PaymentProviderError as exc:
        log.warning(
            "payment_start_failed",
            order_id=str(order.id),
            provider=order.provider,
            error=str(exc),
        )
        raise PaymentUnavailableError() from exc

    # Two clicks at once may both get here: the first one saved wins and both
    # students' tabs open that page.
    await session.execute(
        update(Order)
        .where(
            Order.id == order.id,
            Order.checkout_url.is_(None),
            # Cancelled in another tab meanwhile: never send the student to pay it.
            Order.status == "pending",
        )
        .values(checkout_url=payment.redirect_url, provider_ref=payment.provider_ref)
        .execution_options(synchronize_session=False)
    )
    await session.refresh(order)
    if order.checkout_url is None:
        raise ConflictError("This order is no longer waiting for payment.", reason=order.status)
    return order.checkout_url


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


async def orders_of(
    session: AsyncSession, user_id: UUID, *, before: UUID | None, limit: int
) -> list[Order]:
    """The orders this person pays, newest first; ``before`` continues a list (#444)."""
    query = select(Order).where(Order.tenant_id == current_tenant(), Order.user_id == user_id)
    if before is not None:
        # Ids are UUIDv7: their order is the order in time.
        query = query.where(Order.id < before)
    return list(await session.scalars(query.order_by(Order.id.desc()).limit(limit)))


async def orders_about(session: AsyncSession, user_id: UUID, *, limit: int) -> list[Order]:
    """Orders the person paid or that are for them, newest first (admin page, #422)."""
    rows = await session.scalars(
        select(Order)
        .where(
            Order.tenant_id == current_tenant(),
            or_(Order.user_id == user_id, Order.student_id == user_id),
        )
        .order_by(Order.id.desc())
        .limit(limit)
    )
    return list(rows)


def can_cancel(order: Order) -> bool:
    """Whether the student can cancel the order: unpaid, and no payment was started.

    After a transfer reference, a screenshot or an opened payment page, money may
    be on its way. Ending the order then could make the student pay twice.
    """
    return (
        order.status == "pending"
        and order.customer_reference is None
        and order.proof_status is None
        and order.checkout_url is None
    )


async def cancel_order(session: AsyncSession, order_id: UUID, *, user_id: UUID) -> Order:
    """End the student's own unpaid order now and release its seats.

    It becomes ``expired``, as if its time had run out, so a transfer that still
    arrives can be confirmed like any late payment. Repeating it changes nothing.

    Raises:
        NotFoundError: Not the caller's order.
        PaymentStartedError: The student may have paid already.
        InvalidTransitionError: The order is paid, failed or refunded.
    """
    # Lock it: a payment, the expiry task or a second click may come at the same time.
    order = await session.scalar(
        select(Order)
        .where(Order.tenant_id == current_tenant(), Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
    )
    if order is None:
        raise NotFoundError("Order not found.")
    if not check_transition(order.status, "expired"):
        return order
    if not can_cancel(order):
        raise PaymentStartedError()
    order.status = "expired"
    order.expires_at = _now()
    await items.release(session, await items.contents(session, order))
    log.info("order_cancelled", order_id=str(order.id), provider=order.provider)
    return order


async def submit_payment_reference(
    session: AsyncSession, order_id: UUID, *, user_id: UUID, reference: str
) -> Order:
    """Record the student's transfer reference on their pending order."""
    order = await get_order(session, order_id, user_id=user_id)
    if order.status != "pending":
        raise ConflictError("This order is no longer waiting for payment.", reason=order.status)
    order.customer_reference = reference.strip()[:120]
    await tell_team(session, order)
    return order


async def tell_team(session: AsyncSession, order: Order) -> None:
    """Email the team that a payment waits for them (#464).

    Once per order: a new reference or a second screenshot is the same payment.
    The email names no student and no reference; those stay behind the admin login.
    """
    locale = await get_locale(session)
    item = (await items.describe_orders(session, [order])).get(order.id)
    await enqueue_job(
        session,
        "notifications.send_payment_waiting",
        {
            "order_number": order_number(order.id),
            **item_payload(order, item, locale),
            "amount_minor": order.amount_minor,
            "currency": order.currency,
        },
        tenant_id=current_tenant(),
        dedupe_key=f"payment-waiting:{order.id}",
    )


def transfer_sent() -> ColumnElement[bool]:
    """Orders whose student sent a transfer reference or a screenshot."""
    return or_(Order.customer_reference.is_not(None), Order.proof_status == "clean")


async def count_waiting(session: AsyncSession, *, late_days: int) -> tuple[int, int]:
    """Payments the team has to check in this tenant (#464).

    Returns:
        Pending orders with a transfer reference or a screenshot, then orders that
        expired like that in the last ``late_days``: the money may be here and the
        place is gone.
    """
    rows = await session.execute(
        select(Order.status, func.count())
        .where(
            Order.tenant_id == current_tenant(),
            transfer_sent(),
            or_(
                Order.status == "pending",
                and_(
                    Order.status == "expired",
                    Order.expires_at >= _now() - timedelta(days=late_days),
                ),
            ),
        )
        .group_by(Order.status)
    )
    counts = {status: count for status, count in rows}
    return counts.get("pending", 0), counts.get("expired", 0)


async def mark_paid(
    session: AsyncSession,
    order_id: UUID,
    *,
    provider_ref: str | None,
    payment_id: str | None = None,
    source: str = "paid",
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
        # Read again even if the caller loaded it: another admin may have just confirmed it.
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFoundError("Order not found.")
    if not check_transition(order.status, "paid"):
        return False

    # Late payment: the seats were released when the hold expired, so take them again
    # (all of them, or the error undoes everything and the admin sees why).
    if order.status == "expired":
        await items.reserve(
            session, await items.contents(session, order), order.learner_id, late=True
        )

    order.status = "paid"
    order.paid_at = _now()
    order.provider_ref = order.provider_ref or provider_ref
    order.provider_payment_id = payment_id or order.provider_payment_id
    await items.grant(session, order, source=source)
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
            "student_id": str(order.learner_id),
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


async def student_name(session: AsyncSession, order: Order) -> str | None:
    """Name of the child the order is for; None when the payer is the student."""
    if order.student_id is None:
        return None
    contact = await get_user_contact(session, order.student_id)
    return contact.full_name if contact else None


def item_payload(order: Order, item: items.ItemInfo | None, locale: str) -> dict[str, Any]:
    """What was bought, for the emails; group details stay empty for a recorded course."""
    ar = locale == "ar"
    return {
        "item_type": order.item_type,
        "course_title": (item.course_title_ar if ar else item.course_title_en) if item else "",
        "cohort_name": (item.name_ar if ar else item.name_en) if item else "",
        "cohort_starts_on": item.starts_on.isoformat() if item and item.starts_on else "",
        "timezone": item.timezone if item else "Africa/Cairo",
        # The courses of a series, each with its group.
        "contents": [
            {
                "course_title": x.course_title_ar if ar else x.course_title_en,
                "cohort_name": x.name_ar if ar else x.name_en,
                "cohort_starts_on": x.starts_on.isoformat() if x.starts_on else "",
            }
            for x in (item.contents if item else [])
        ],
    }


async def _enqueue_receipt(session: AsyncSession, order: Order) -> None:
    """Queue the "payment confirmed" receipt email in the same transaction (#114).

    Enqueued here rather than from the ``billing.order_paid`` event because the
    email needs the buyer's contact and the cohort's names, which billing can
    look up. The dedupe key guarantees one receipt per order, even if the
    payment is confirmed twice.
    """
    contact = await get_user_contact(session, order.user_id)
    if contact is None:
        return
    item = (await items.describe_orders(session, [order])).get(order.id)
    await enqueue_job(
        session,
        "notifications.send_payment_receipt",
        {
            "email": contact.email,
            "name": contact.full_name,
            "locale": contact.locale,
            "order_number": order_number(order.id),
            **item_payload(order, item, contact.locale),
            "amount_minor": order.amount_minor,
            # Paid before for courses of the series (#327): its own line in the receipt.
            "credit_minor": order.credit_minor,
            "currency": order.currency,
            "paid_at": (order.paid_at or _now()).isoformat(),
            "schedule": await items.schedule(session, order),
            "student": await student_name(session, order) or "",
            # Erasing the student finds this email too (#373).
            "user_id": str(order.learner_id),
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
    if contact is None or order.expires_at is None:
        return
    item = (await items.describe_orders(session, [order])).get(order.id)
    await enqueue_job(
        session,
        "notifications.send_instapay_instructions",
        {
            "email": contact.email,
            "name": contact.full_name,
            "locale": contact.locale,
            "order_id": str(order.id),
            "order_number": order_number(order.id),
            **item_payload(order, item, contact.locale),
            "pay_to": instructions.get("pay_to") or "",
            "holder": instructions.get("holder") or "",
            "amount_minor": order.amount_minor,
            "currency": order.currency,
            "reference_code": order.provider_ref or "",
            "expires_at": order.expires_at.isoformat(),
            "student": await student_name(session, order) or "",
            # Erasing the student finds this email too (#373).
            "user_id": str(order.learner_id),
        },
        tenant_id=current_tenant(),
        dedupe_key=f"instapay:{order.id}",
    )


async def count_orders(session: AsyncSession) -> tuple[dict[tuple[str, str], int], int]:
    """Order counts for the dashboards, over all tenants (#118).

    Returns:
        Counts keyed by (status, provider), and how many pending orders already
        carry a payment reference that an admin should check.
    """
    rows = await session.execute(
        select(
            Order.status, Order.provider, func.count(), func.count(Order.customer_reference)
        ).group_by(Order.status, Order.provider)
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
        await items.release(session, await items.contents(session, order))
    return len(stale)
