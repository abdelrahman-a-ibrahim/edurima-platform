"""Endpoints of "tell me when it opens" (#454): the visitor's requests, and the admin's list."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import CurrentUser, Principal, require_role
from edurima.modules.cohorts import launches
from edurima.modules.cohorts.launches import ByHand, Product

router = APIRouter(tags=["launch alerts"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class LaunchAlertsOut(BaseModel):
    """What the caller waits for."""

    products: list[Product]
    # False for students aged 9 to 17 and accounts without an address.
    can_ask: bool


class LaunchCountOut(BaseModel):
    """People who wait for one product."""

    product: Product
    waiting: int
    # Opens with its first group; the others are announced by an admin.
    automatic: bool


class LaunchSentOut(BaseModel):
    """How many people will be told."""

    people: int


async def _mine(session: ReadSession, user: Principal) -> LaunchAlertsOut:
    """The caller's requests."""
    return LaunchAlertsOut(
        products=await launches.asked(session, user.user_id),  # type: ignore[arg-type]
        can_ask=await launches.can_ask(session, user.user_id),
    )


@router.get("/me/launch-alerts")
async def my_launch_alerts(user: CurrentUser, session: ReadSession) -> LaunchAlertsOut:
    """The products the caller wants to hear about."""
    return await _mine(session, user)


@router.put("/me/launch-alerts/{product}")
async def turn_launch_alert_on(
    product: Product, user: CurrentUser, session: WriteSession
) -> LaunchAlertsOut:
    """Ask for one email when the product opens."""
    await launches.turn_on(session, product, user.user_id)
    return await _mine(session, user)


@router.delete("/me/launch-alerts/{product}")
async def turn_launch_alert_off(
    product: Product, user: CurrentUser, session: WriteSession
) -> LaunchAlertsOut:
    """Take the request back."""
    await launches.turn_off(session, product, user.user_id)
    return await _mine(session, user)


@router.get("/admin/launch-alerts", tags=["admin"])
async def launch_counts(admin: AdminUser, session: ReadSession) -> list[LaunchCountOut]:
    """How many people wait for each product."""
    counts = await launches.waiting(session)
    return [
        LaunchCountOut(
            product=product,
            waiting=counts[product],
            automatic=product in launches.OPEN_WITH_A_GROUP,
        )
        for product in launches.PRODUCTS
    ]


@router.post("/admin/launch-alerts/{product}/send", tags=["admin"])
async def send_launch_alert(
    product: ByHand, request: Request, admin: AdminUser, session: WriteSession
) -> LaunchSentOut:
    """Tell everyone who waits for a product that it is open; the emails go out by themselves."""
    people = await launches.announce(session, {product})
    if people:
        await audit(
            session,
            request,
            admin,
            action="launch.announce",
            target_type="launch",
            # A product has no id: the entry is about the whole academy.
            target_id=current_tenant(),
            after={"product": product, "people": people},
        )
    return LaunchSentOut(people=people)
