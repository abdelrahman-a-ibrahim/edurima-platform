"""Checkout, order status and the admin payments queue.

Student endpoints require login (and the CSRF header for writes). Admin
endpoints additionally require the ``admin`` role.
"""

from dataclasses import asdict
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import BadRequestError, UnauthorizedError
from edurima.core.logging import get_logger
from edurima.core.storage import Storage
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import changed, snapshot
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import (
    AppSettings,
    CurrentUser,
    Principal,
    client_ip,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.auth.service import UserContact, get_user_contact, get_user_contacts
from edurima.modules.billing import (
    coupons_admin,
    items,
    proofs,
    refund_requests,
    refunds,
    service,
    students,
    transfers,
)
from edurima.modules.billing.models import (
    ORDER_STATUSES,
    Coupon,
    Order,
    OrderRefund,
    RefundRequest,
)
from edurima.modules.billing.pricing import quote
from edurima.modules.billing.providers.instapay import instructions
from edurima.modules.billing.refund_policy import Verdict, verdict
from edurima.modules.billing.schemas import (
    AdminCouponIn,
    AdminCouponOut,
    AdminCouponPatch,
    AdminOrderOut,
    AdminRefundRequestOut,
    AskGuardianIn,
    AskRefundIn,
    CheckoutIn,
    CheckoutStudentsOut,
    DeclineRefundIn,
    MarkPaidOut,
    MyOrderOut,
    MyRefundOut,
    MyRefundRequestOut,
    OrderItemOut,
    OrderOut,
    OrderRefundViewOut,
    PayIn,
    PaymentOut,
    PaymentReferenceIn,
    ProofConfirmIn,
    ProofUploadIn,
    ProofUploadOut,
    ProofViewOut,
    RefundIn,
    RefundOut,
    RefundPolicyOut,
    RefundResultOut,
    SeriesQuoteOut,
)
from edurima.modules.terms.service import check_version, record

router = APIRouter(tags=["billing"])
log = get_logger(__name__)

AdminUser = Annotated[Principal, Depends(require_role("admin"))]


async def _payment(session: AsyncSession, order: Order, settings: Settings) -> PaymentOut | None:
    """Rebuild payment instructions for a pending order (works for retries too)."""
    if order.status != "pending":
        return None
    if order.provider == "instapay":
        return PaymentOut(
            instructions=instructions(
                await transfers.get_rules(session, settings),
                amount_minor=order.amount_minor,
                currency=order.currency,
                code=order.provider_ref,
            )
        )
    return None


async def _item_out(session: AsyncSession, order: Order) -> OrderItemOut | None:
    """Describe what was bought (titles and groups) for the order pages."""
    item = (await items.describe_orders(session, [order])).get(order.id)
    return OrderItemOut(**asdict(item)) if item else None


def _policy_out(found: Verdict) -> RefundPolicyOut:
    """What the policy says, without the prices it was worked out from."""
    return RefundPolicyOut.model_validate(found, from_attributes=True)


async def _order_out(session: AsyncSession, order: Order, settings: Settings) -> OrderOut:
    """Build the owner's view of an order, including what was bought."""
    # Most orders have no refund: ask only when there can be one.
    given_back: list[OrderRefund] = []
    if order.refunded_minor or order.status in ("paid", "refunded"):
        given_back = (await refunds.of_orders(session, {order.id}))[order.id]
    return OrderOut(
        id=order.id,
        status=order.status,
        item_type=order.item_type,
        item_id=order.item_id,
        currency=order.currency,
        subtotal_minor=order.subtotal_minor,
        credit_minor=order.credit_minor,
        discount_minor=order.discount_minor,
        amount_minor=order.amount_minor,
        provider=order.provider,
        customer_reference=order.customer_reference,
        proof_status=order.proof_status,
        expires_at=order.expires_at,
        paid_at=order.paid_at,
        can_cancel=service.can_cancel(order),
        refunded_minor=order.refunded_minor,
        returned_item_ids=sorted(refunds.returned_items(given_back)),
        # Closing a course without money is a row too, but not one for the receipt.
        refunds=[
            MyRefundOut(amount_minor=r.amount_minor, created_at=r.created_at)
            for r in given_back
            if r.amount_minor
        ],
        payment=await _payment(session, order, settings),
        item=await _item_out(session, order),
        student_name=await service.student_name(session, order),
    )


@router.post("/checkout", status_code=201)
async def checkout(
    body: CheckoutIn,
    request: Request,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=80)],
) -> OrderOut:
    """Order a seat, a recorded course or a series; returns the order and how to pay it.

    Requires an ``Idempotency-Key`` header: retrying with the same key returns
    the same order instead of creating a second one.
    """
    await enforce_rate_limit(
        request, f"checkout:user:{user.user_id}", limit=10, window_seconds=3600
    )
    check_version(body.terms)
    contact = await get_user_contact(session, user.user_id)
    if contact is None:
        raise UnauthorizedError()
    outcome = await service.checkout(
        session,
        settings,
        buyer=service.Buyer(contact.user_id, contact.email, contact.full_name),
        item_type=body.item_type,
        item_id=body.item_id,
        cohort_ids=set(body.cohort_ids),
        student_id=body.student_id,
        currency=body.currency,
        provider_name=body.provider,
        coupon_code=body.coupon_code,
        seen_minor=body.seen_minor,
        idempotency_key=idempotency_key,
    )
    await record(
        session,
        user_id=user.user_id,
        place="checkout",
        locale=body.terms.locale,
        ip=client_ip(request, settings),
        order_id=outcome.order.id,
    )
    return await _order_out(session, outcome.order, settings)


@router.get("/checkout/students")
async def checkout_students(
    user: CurrentUser,
    session: ReadSession,
    settings: AppSettings,
    cohort_id: UUID | None = None,
    course_id: UUID | None = None,
) -> CheckoutStudentsOut:
    """Who the caller could buy this group or recorded course for, and why not (#374, #403).

    Takes exactly one of the two ids. For display: checkout checks again.
    """
    if (cohort_id is None) == (course_id is None):
        raise BadRequestError("Send cohort_id or course_id, not both.", reason="one_item")
    line = await students.line_for(session, cohort_id, course_id)
    return await students.options(session, settings, user.user_id, line)


@router.post("/checkout/ask-guardian", status_code=202)
async def ask_guardian(
    body: AskGuardianIn,
    request: Request,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
) -> None:
    """A child asks their guardian, by email, to buy a place or a recorded course (#374)."""
    await enforce_rate_limit(
        request, f"ask-guardian:user:{user.user_id}", limit=10, window_seconds=86400
    )
    line = await students.line_for(session, body.cohort_id, body.course_id)
    await students.ask_guardian(session, settings, user.user_id, line)


@router.get("/me/series/{series_id}/quote")
async def series_quote(
    series_id: UUID,
    user: CurrentUser,
    session: ReadSession,
    currency: Annotated[Literal["EGP", "USD"], Query()] = "EGP",
) -> SeriesQuoteOut:
    """What the full series costs the caller, given the courses they already have (#327).

    For display: checkout computes the price again.
    """
    item = await items.load(session, "series", series_id, [])
    price = item.price_egp_minor if currency == "EGP" else item.price_usd_minor
    paid = await items.paid_before(session, series_id, user.user_id, currency)
    q = await quote(
        session,
        base_price_minor=price,
        currency=currency,
        user_id=user.user_id,
        item_id=series_id,
        coupon_code=None,
        paid_before_minor=paid,
    )
    return SeriesQuoteOut(
        currency=currency,
        price_minor=price,
        credit_minor=q.credit_minor,
        amount_minor=q.amount_minor,
        owned_course_ids=await items.owned_in_series(session, series_id, user.user_id),
        bought=await items.bought_series(session, series_id, user.user_id),
    )


@router.get("/me/orders")
async def my_orders(
    user: CurrentUser,
    session: ReadSession,
    # The last id of the page before this one.
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[MyOrderOut]:
    """Every order the caller pays or paid, newest first (#444).

    A child sees nothing about an order their guardian paid: it is the guardian's.
    """
    rows = await service.orders_of(session, user.user_id, before=before, limit=limit)
    names = await items.describe_orders(session, rows)
    children = await get_user_contacts(session, {o.student_id for o in rows if o.student_id})
    out = []
    for o in rows:
        item = names.get(o.id)
        child = children.get(o.student_id) if o.student_id else None
        out.append(
            MyOrderOut(
                id=o.id,
                order_number=service.order_number(o.id),
                status=o.status,
                item_type=o.item_type,
                currency=o.currency,
                amount_minor=o.amount_minor,
                refunded_minor=o.refunded_minor,
                created_at=o.created_at,
                expires_at=o.expires_at,
                paid_at=o.paid_at,
                item=OrderItemOut(**asdict(item)) if item else None,
                student_name=child.full_name if child else None,
            )
        )
    return out


@router.get("/orders/{order_id}")
async def get_order(
    order_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> OrderOut:
    """Return one of the caller's orders (others' orders look like 404)."""
    order = await service.get_order(session, order_id, user_id=user.user_id)
    return await _order_out(session, order, settings)


@router.get("/orders/{order_id}/refund-request")
async def refund_view(
    order_id: UUID, user: CurrentUser, session: ReadSession
) -> OrderRefundViewOut:
    """What the refund policy says about the caller's order, and their last request (#487)."""
    order = await service.get_order(session, order_id, user_id=user.user_id)
    can_ask, last = refund_requests.can_ask(order), await refund_requests.latest(session, order.id)
    return OrderRefundViewOut(
        can_ask=can_ask and (last is None or last.status != "open"),
        policy=_policy_out(await verdict(session, order)) if can_ask else None,
        request=MyRefundRequestOut.model_validate(last, from_attributes=True) if last else None,
    )


@router.post("/orders/{order_id}/refund-request", status_code=204)
async def ask_refund(
    order_id: UUID, body: AskRefundIn, request: Request, user: CurrentUser, session: WriteSession
) -> None:
    """Ask for the money back. A person answers; a repeated click changes nothing."""
    await enforce_rate_limit(
        request, f"refund-request:user:{user.user_id}", limit=10, window_seconds=86400
    )
    await refund_requests.ask(session, user.user_id, order_id, body.reason)


@router.delete("/orders/{order_id}/refund-request", status_code=204)
async def withdraw_refund(order_id: UUID, user: CurrentUser, session: WriteSession) -> None:
    """Take the open request back."""
    await refund_requests.withdraw(session, user.user_id, order_id)


@router.post("/orders/{order_id}/pay")
async def start_payment(
    order_id: UUID,
    body: PayIn,
    request: Request,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
) -> PaymentOut:
    """Open the hosted payment page of a pending order (Paymob, #101).

    Safe to repeat: the same order always gets the same page.
    """
    await enforce_rate_limit(request, f"pay:user:{user.user_id}", limit=20, window_seconds=3600)
    url = await service.start_payment(
        session, settings, order_id, user_id=user.user_id, locale=body.locale
    )
    return PaymentOut(redirect_url=url)


@router.post("/orders/{order_id}/cancel")
async def cancel_order(
    order_id: UUID, user: CurrentUser, session: WriteSession, settings: AppSettings
) -> OrderOut:
    """Cancel an unpaid order and release its seats, e.g. to pay in another way."""
    order = await service.cancel_order(session, order_id, user_id=user.user_id)
    return await _order_out(session, order, settings)


@router.post("/orders/{order_id}/payment-reference")
async def submit_payment_reference(
    order_id: UUID,
    body: PaymentReferenceIn,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
) -> OrderOut:
    """Attach the InstaPay transfer reference so an admin can match the payment."""
    order = await service.submit_payment_reference(
        session, order_id, user_id=user.user_id, reference=body.reference
    )
    return await _order_out(session, order, settings)


# --- Payment proof (#152) --------------------------------------------------------------
@router.post("/orders/{order_id}/payment-proof/upload")
async def start_payment_proof_upload(
    order_id: UUID,
    body: ProofUploadIn,
    request: Request,
    user: CurrentUser,
    session: ReadSession,
    settings: AppSettings,
    storage: Storage,
) -> ProofUploadOut:
    """Signed URL to upload a screenshot of the transfer straight to private storage."""
    await enforce_rate_limit(request, f"proof:user:{user.user_id}", limit=20, window_seconds=3600)
    ticket = await proofs.start_upload(
        session,
        storage,
        settings,
        order_id,
        user_id=user.user_id,
        content_type=body.content_type,
        size=body.size,
    )
    return ProofUploadOut(**asdict(ticket))


@router.put("/orders/{order_id}/payment-proof")
async def confirm_payment_proof(
    order_id: UUID,
    body: ProofConfirmIn,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
    storage: Storage,
) -> OrderOut:
    """Attach a finished upload; it is scanned before an admin can open it."""
    order = await proofs.confirm_upload(
        session, storage, settings, order_id, user_id=user.user_id, key=body.key
    )
    return await _order_out(session, order, settings)


@router.get("/admin/orders/{order_id}/payment-proof")
async def admin_payment_proof(
    order_id: UUID,
    _: AdminUser,
    session: ReadSession,
    settings: AppSettings,
    storage: Storage,
) -> ProofViewOut:
    """Short-lived link to a screenshot that passed the antivirus scan."""
    ticket = await proofs.view_url(session, storage, settings, order_id)
    return ProofViewOut(url=ticket.url, expires_at=ticket.expires_at)


# --- Admin payments queue (#107, part of #111) ------------------------------------------
def _admin_order_out(
    o: Order,
    contacts: dict[UUID, UserContact],
    names: dict[UUID, items.ItemInfo],
    given_back: list[OrderRefund],
    asked: RefundRequest | None = None,
) -> AdminOrderOut:
    """One row of the admin orders table."""
    contact = contacts.get(o.user_id)
    student = contacts.get(o.student_id) if o.student_id else None
    item = names.get(o.id)
    return AdminOrderOut(
        id=o.id,
        user_id=o.user_id,
        status=o.status,
        item_type=o.item_type,
        item_id=o.item_id,
        currency=o.currency,
        amount_minor=o.amount_minor,
        provider=o.provider,
        provider_ref=o.provider_ref,
        customer_reference=o.customer_reference,
        proof_status=o.proof_status,
        created_at=o.created_at,
        expires_at=o.expires_at,
        paid_at=o.paid_at,
        order_number=service.order_number(o.id),
        customer_name=contact.full_name if contact else None,
        customer_email=contact.email if contact else None,
        student_name=student.full_name if student else None,
        item=OrderItemOut(**asdict(item)) if item else None,
        refunded_minor=o.refunded_minor,
        refunds=[RefundOut.model_validate(r, from_attributes=True) for r in given_back],
        refund_request=AdminRefundRequestOut(
            reason=asked.reason,
            created_at=asked.created_at,
            policy=_policy_out(refund_requests.policy_of(asked)),
        )
        if asked
        else None,
    )


@router.get("/admin/orders")
async def admin_list_orders(
    admin: AdminUser,
    session: ReadSession,
    status: Annotated[str, Query(pattern="^(" + "|".join(ORDER_STATUSES) + ")$")] = "pending",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    # Only orders whose student waits for an answer about a refund (#487).
    refund_requested: bool = False,
    # The short number students quote to support (any status when given).
    order_number: Annotated[str | None, Query(pattern="^[0-9A-Fa-f]{8}$")] = None,
) -> list[AdminOrderOut]:
    """List orders by status (the InstaPay confirmation queue), or find one by its number."""
    # The confirmation queue (pending) is oldest first; history is newest first.
    order_by = Order.id.asc() if status == "pending" else Order.id.desc()
    query = select(Order).where(Order.tenant_id == current_tenant())
    if order_number:
        # Last 8 hex digits of the id (see service.order_number), whatever the status.
        query = query.where(
            func.right(func.replace(cast(Order.id, String), "-", ""), 8) == order_number.lower()
        )
    else:
        query = query.where(Order.status == status)
    if refund_requested:
        rows = await refund_requests.list_open_orders(session, limit=limit)
    else:
        rows = list(await session.scalars(query.order_by(order_by).limit(limit)))
    # Names, emails and cohort titles in a few batched lookups (not per row).
    contacts = await get_user_contacts(
        session, {o.user_id for o in rows} | {o.learner_id for o in rows}
    )
    names = await items.describe_orders(session, rows)
    given_back = await refunds.of_orders(session, {o.id for o in rows})
    asked = await refund_requests.open_for(session, {o.id for o in rows})
    return [_admin_order_out(o, contacts, names, given_back[o.id], asked.get(o.id)) for o in rows]


@router.post("/admin/orders/{order_id}/mark-paid")
async def admin_mark_paid(
    order_id: UUID, request: Request, admin: AdminUser, session: WriteSession
) -> MarkPaidOut:
    """Confirm an InstaPay transfer arrived: enrolls the student and emails the receipt.

    Idempotent: confirming twice changes nothing the second time. A real change
    is written to the audit log in the same transaction (#153).
    """
    # The order as it was, for the audit trail.
    fields = ("status", "amount_minor", "currency")
    before = snapshot(await service.get_order(session, order_id, user_id=None), fields)
    changed = await service.mark_paid(session, order_id, provider_ref=None)
    log.info(
        "admin_mark_paid", admin_id=str(admin.user_id), order_id=str(order_id), changed=changed
    )
    order = await service.get_order(session, order_id, user_id=None)
    # Audit only real changes (a repeated click changes nothing).
    if changed:
        await audit(
            session,
            request,
            admin,
            action="order.mark_paid",
            target_type="order",
            target_id=order_id,
            before=before,
            after=snapshot(order, fields),
        )
    return MarkPaidOut(changed=changed, status=order.status)


@router.post("/admin/orders/{order_id}/refund")
async def admin_refund(
    order_id: UUID,
    body: RefundIn,
    request: Request,
    admin: AdminUser,
    session: WriteSession,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=80)],
) -> RefundResultOut:
    """Record money that was already given back, and close the courses it was for (#421).

    This doesn't move money. A repeated request with the same ``Idempotency-Key``
    changes nothing.
    """
    order, done = await refunds.record_refund(
        session,
        order_id,
        refunds.Refund(
            amount_minor=body.amount_minor,
            reason=body.reason,
            reference=(body.reference or "").strip() or None,
            item_ids=frozenset(body.item_ids),
        ),
        idempotency_key=idempotency_key,
    )
    # A repeated click leaves one entry.
    if done:
        await audit(
            session,
            request,
            admin,
            action="order.refund",
            target_type="order",
            target_id=order_id,
            before={"refunded_minor": order.refunded_minor - body.amount_minor},
            after={
                "refunded_minor": order.refunded_minor,
                "currency": order.currency,
                "status": order.status,
                "reason": body.reason,
                "closed": sorted(str(x) for x in body.item_ids),
            },
        )
    return RefundResultOut(changed=done, status=order.status, refunded_minor=order.refunded_minor)


@router.post("/admin/orders/{order_id}/refund-request/decline", status_code=204)
async def admin_decline_refund(
    order_id: UUID, body: DeclineRefundIn, request: Request, admin: AdminUser, session: WriteSession
) -> None:
    """Say no to a refund request; the student gets the reason by email. Audited (#487)."""
    asked = await refund_requests.decline(session, order_id, body.answer)
    await audit(
        session,
        request,
        admin,
        action="order.refund_declined",
        target_type="order",
        target_id=order_id,
        # The texts are personal: they stay with the request.
        after={"inside": asked.policy["inside"], "amount_minor": asked.policy["amount_minor"]},
    )


# ---------------------------------------------------------------- Coupons (#115)
def _coupon_out(c: Coupon) -> AdminCouponOut:
    """One coupon row."""
    return AdminCouponOut(
        id=c.id,
        code=c.code,
        kind=c.kind,
        value=c.value,
        currency=c.currency,
        starts_at=c.starts_at,
        expires_at=c.expires_at,
        max_uses=c.max_uses,
        used_count=c.used_count,
        per_user_limit=c.per_user_limit,
        applies_to_item_id=c.applies_to_item_id,
        is_active=c.is_active,
    )


@router.get("/admin/coupons")
async def admin_list_coupons(admin: AdminUser, session: ReadSession) -> list[AdminCouponOut]:
    """All coupons, newest first, with how often each was used."""
    return [_coupon_out(c) for c in await coupons_admin.list_coupons(session)]


@router.post("/admin/coupons", status_code=201)
async def admin_create_coupon(
    body: AdminCouponIn, request: Request, admin: AdminUser, session: WriteSession
) -> AdminCouponOut:
    """Create a coupon (codes are case-insensitive and unique); audited (#153)."""
    fields = body.model_dump()
    coupon = await coupons_admin.create_coupon(session, fields)
    log.info("admin_coupon_created", admin_id=str(admin.user_id), coupon_id=str(coupon.id))
    await audit(
        session,
        request,
        admin,
        action="coupon.create",
        target_type="coupon",
        target_id=coupon.id,
        after=snapshot(coupon, fields),
    )
    return _coupon_out(coupon)


@router.patch("/admin/coupons/{coupon_id}")
async def admin_update_coupon(
    coupon_id: UUID,
    body: AdminCouponPatch,
    request: Request,
    admin: AdminUser,
    session: WriteSession,
) -> AdminCouponOut:
    """Edit a coupon or switch it off (``is_active: false``); used coupons keep their terms.

    The changed fields are audited before and after (#153).
    """
    changes = body.model_dump(exclude_unset=True)
    # Every editable field, so side effects of the update (a cleared currency) are logged too.
    fields = AdminCouponPatch.model_fields
    before = snapshot(await coupons_admin.get_coupon(session, coupon_id), fields)
    coupon = await coupons_admin.update_coupon(session, coupon_id, changes)
    old, new = changed(before, snapshot(coupon, fields))
    await audit(
        session,
        request,
        admin,
        action="coupon.update",
        target_type="coupon",
        target_id=coupon_id,
        before=old,
        after=new,
    )
    log.info(
        "admin_coupon_updated",
        admin_id=str(admin.user_id),
        coupon_id=str(coupon_id),
        fields=sorted(changes),
    )
    return _coupon_out(coupon)
