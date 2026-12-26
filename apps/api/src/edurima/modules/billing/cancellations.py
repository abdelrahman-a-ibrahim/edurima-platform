"""Call a live group off: orders, waitlist, emails, and the money to return (#465).

Nothing here moves money. Cancelling ends what was not paid yet and tells
everybody once. The paid places stay open until an admin records each refund
(``refunds``) or moves the student to another group, and until then they are listed.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import Reader, active_users, get_readers, get_user_contacts
from edurima.modules.billing import items
from edurima.modules.billing.models import Order, OrderItem
from edurima.modules.billing.service import order_number, transfer_sent
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts import admin as cohorts
from edurima.modules.cohorts import waitlist
from edurima.modules.cohorts.models import Cohort
from edurima.modules.learning.service import PaidPlace, list_cohort_members, list_paid_places


@dataclass(frozen=True)
class ToReturn:
    """A paid place whose money, or place, the student still waits for."""

    place: PaidPlace
    order: Order

    @property
    def left_minor(self) -> int:
        """What was paid and not returned yet, for the whole order."""
        return self.order.amount_minor - self.order.refunded_minor


@dataclass(frozen=True)
class Touched:
    """Whom cancelling a group concerns."""

    students: int
    unpaid: int
    waiting: int


async def list_to_return(
    session: AsyncSession, cohort_ids: set[UUID] | None = None
) -> list[ToReturn]:
    """Paid places in these groups; without ``cohort_ids`` in every cancelled group."""
    if cohort_ids is None:
        cohort_ids = await cohorts.cancelled_ids(session)
    places = await list_paid_places(session, cohort_ids)
    if not places:
        return []
    rows = await session.scalars(
        select(Order).where(
            Order.tenant_id == current_tenant(), Order.id.in_({p.order_id for p in places})
        )
    )
    orders = {order.id: order for order in rows}
    found = [ToReturn(p, orders[p.order_id]) for p in places if p.order_id in orders]
    # Free with a coupon, or the money is back already: nothing to return.
    return [x for x in found if x.left_minor > 0]


def _has(cohort_id: UUID) -> ColumnElement[bool]:
    """Orders with a place in the group, alone or as part of a series."""
    in_series = select(OrderItem.order_id).where(
        OrderItem.tenant_id == current_tenant(), OrderItem.item_id == cohort_id
    )
    return and_(
        Order.tenant_id == current_tenant(),
        or_(Order.item_id == cohort_id, Order.id.in_(in_series)),
    )


async def _pending(session: AsyncSession, cohort_id: UUID, *, lock: bool) -> list[Order]:
    """Unpaid orders with a place in the group, alone or as part of a series."""
    query = select(Order).where(_has(cohort_id), Order.status == "pending").order_by(Order.id)
    if lock:
        # A payment that is being confirmed right now is finished first.
        query = query.with_for_update().execution_options(populate_existing=True)
    return list(await session.scalars(query))


async def list_sent(session: AsyncSession, cohort_id: UUID) -> list[Order]:
    """Ended orders of the group whose student says the money was sent, newest first.

    Nobody confirmed these, so the bank app has to tell whether it arrived.
    """
    rows = await session.scalars(
        select(Order)
        .where(_has(cohort_id), Order.status == "expired", transfer_sent())
        .order_by(Order.id.desc())
    )
    return list(rows)


async def touched(session: AsyncSession, cohort_id: UUID) -> Touched:
    """Whom it concerns, to show before an admin decides."""
    return Touched(
        students=len(await list_cohort_members(session, cohort_id)),
        unpaid=len(await _pending(session, cohort_id, lock=False)),
        waiting=len(await waitlist.list_active(session, cohort_id)),
    )


async def cancel_group(session: AsyncSession, cohort_id: UUID, reason: str) -> Cohort | None:
    """Call the group off and queue one email per person; None if it already was.

    Raises:
        NotFoundError, ConflictError: See ``cohorts.admin.cancel``.
    """
    # Orders before groups, like the sweep that ends unpaid orders, and with a series
    # all its groups: two that lock in opposite orders would wait for each other.
    groups = {cohort_id}
    for order in await _pending(session, cohort_id, lock=True):
        lines = await items.contents(session, order)
        groups |= {line.item_id for line in lines if line.item_type == "cohort"}
    await cohorts.lock(session, groups)
    # From here on nobody gets a seat.
    cohort = await cohorts.cancel(session, cohort_id, reason)
    if cohort is None:
        return None
    waiting = await waitlist.close(session, cohort_id)
    # A series can't be delivered without this group either, so the whole order ends.
    # Money that is on its way arrives for an expired order, which the team hears about.
    # Read again: somebody may have ordered just before the group was locked.
    unpaid = await _pending(session, cohort_id, lock=True)
    for order in unpaid:
        order.status, order.expires_at = "expired", datetime.now(UTC)
        await items.release(session, await items.contents(session, order))
    await session.flush()
    await _tell(session, cohort, reason, unpaid, waiting)
    return cohort


async def _tell(
    session: AsyncSession,
    cohort: Cohort,
    reason: str,
    unpaid: list[Order],
    waiting: Iterable[UUID],
) -> None:
    """One email per person, about the most important thing they had to do with the group."""
    members = await active_users(session, set(await list_cohort_members(session, cohort.id)))
    paid = {x.place.user_id for x in await list_to_return(session, {cohort.id})}
    orders = {order.user_id: order for order in unpaid}
    # Later ones win: a student who also waits for a second place hears about their own.
    parts = {
        **dict.fromkeys(await cohorts.list_instructor_ids(session, cohort.id), "instructor"),
        **dict.fromkeys(waiting, "waitlist"),
        **dict.fromkeys(orders, "unpaid"),
        **{user_id: "paid" if user_id in paid else "free" for user_id in members},
    }
    # About a student we write to the guardian; about an order to whoever made it.
    readers = await get_readers(session, set(parts) - set(orders) | members)
    for user_id, c in (await get_user_contacts(session, set(orders) - members)).items():
        if c.email:
            readers[user_id] = Reader(c.email, c.full_name, c.locale, "")

    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    for user_id, reader in readers.items():
        arabic = reader.locale == "ar"
        part = parts[user_id]
        await enqueue_job(
            session,
            "notifications.send_group_cancelled",
            {
                # Erasing the account finds this email too (#373).
                "user_id": str(user_id),
                "email": reader.email,
                "name": reader.name,
                "locale": reader.locale,
                "student": reader.student,
                "part": part,
                "order_number": order_number(orders[user_id].id) if part == "unpaid" else "",
                "course_title": course.title_ar if arabic else course.title_en,
                "cohort_name": cohort.name_ar if arabic else cohort.name_en,
                "reason": reason,
            },
            tenant_id=current_tenant(),
            dedupe_key=f"group-cancelled:{cohort.id}:{user_id}",
        )
