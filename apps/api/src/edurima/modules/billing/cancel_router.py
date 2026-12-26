"""Cancel a live group and see which money is still to return (#465). Admin only."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.billing import cancellations
from edurima.modules.billing.service import order_number
from edurima.modules.cohorts import admin as cohorts
from edurima.modules.cohorts.admin_router import forget_cached

router = APIRouter(prefix="/admin", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class CancelIn(BaseModel):
    """Why; everybody in the group reads it."""

    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=10, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


class ToReturnOut(BaseModel):
    """A paid place: refund it, or move the student to another group."""

    order_id: UUID
    order_number: str
    currency: str
    # Left of the whole order. For a series that is more than this group's part.
    left_minor: int
    series: bool
    # What a refund closes.
    item_id: UUID
    user_id: UUID
    student: str
    # Who paid, when it wasn't the student.
    payer: str


class SentOut(BaseModel):
    """An ended order whose student says they transferred the money."""

    order_id: UUID
    order_number: str
    currency: str
    amount_minor: int
    payer: str


class CancellationOut(BaseModel):
    """What cancelling this group means, or what is left to do after it."""

    # Empty while the group isn't cancelled.
    reason: str
    students: int
    unpaid: int
    waiting: int
    to_return: list[ToReturnOut]
    # Nobody confirmed these transfers: look for them in the bank app.
    sent: list[SentOut]


async def _out(session: AsyncSession, cohort_id: UUID) -> CancellationOut:
    """The numbers and the paid places of one group."""
    cohort = await cohorts.get_cohort_row(session, cohort_id)
    count = await cancellations.touched(session, cohort_id)
    rows = await cancellations.list_to_return(session, {cohort_id})
    sent = await cancellations.list_sent(session, cohort_id) if cohort.cancel_reason else []
    people = await get_user_contacts(
        session,
        {x.place.user_id for x in rows}
        | {x.order.user_id for x in rows}
        | {order.user_id for order in sent},
    )
    names = {user_id: c.full_name for user_id, c in people.items()}
    return CancellationOut(
        reason=cohort.cancel_reason or "",
        students=count.students,
        unpaid=count.unpaid,
        waiting=count.waiting,
        to_return=[
            ToReturnOut(
                order_id=x.order.id,
                order_number=order_number(x.order.id),
                currency=x.order.currency,
                left_minor=x.left_minor,
                series=x.order.item_type == "series",
                item_id=x.place.item_id,
                user_id=x.place.user_id,
                student=names.get(x.place.user_id, ""),
                payer="" if x.order.user_id == x.place.user_id else names.get(x.order.user_id, ""),
            )
            for x in rows
        ],
        sent=[
            SentOut(
                order_id=order.id,
                order_number=order_number(order.id),
                currency=order.currency,
                amount_minor=order.amount_minor,
                payer=names.get(order.user_id, ""),
            )
            for order in sent
        ],
    )


@router.get("/cohorts/{cohort_id}/cancellation")
async def cohort_cancellation(
    cohort_id: UUID, _: AdminUser, session: ReadSession
) -> CancellationOut:
    """Whom cancelling concerns; after it, the paid places that still wait."""
    return await _out(session, cohort_id)


@router.post("/cohorts/{cohort_id}/cancel")
async def cancel_cohort(
    cohort_id: UUID, body: CancelIn, request: Request, admin: AdminUser, session: WriteSession
) -> CancellationOut:
    """Call the group off and tell its people. Repeating it changes nothing; audited."""
    before = (await cohorts.get_cohort_row(session, cohort_id)).status
    cohort = await cancellations.cancel_group(session, cohort_id, body.reason)
    if cohort is not None:
        await audit(
            session,
            request,
            admin,
            action="cohort.cancel",
            target_type="cohort",
            target_id=cohort_id,
            before={"status": before},
            after={"status": "cancelled", "reason": body.reason},
        )
        await forget_cached(request, cohort.slug)
    return await _out(session, cohort_id)
