"""What can be bought: a seat in a live group, or a recorded course (#30).

The checkout code doesn't care which one it sells: everything that differs
between the two (price source, seats, enrollment, texts) is here.
"""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import NotFoundError
from edurima.modules.billing.models import Order
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.service import (
    get_cohort,
    get_schedule,
    leave_waitlist,
    release_seat,
    reserve_seat,
)
from edurima.modules.learning.lessons import get_course_on_sale
from edurima.modules.learning.service import (
    grant_cohort_access,
    grant_course_access,
    has_cohort_access,
    has_course_access,
)


@dataclass(frozen=True)
class Item:
    """Something on sale, with the prices the database holds."""

    # Shown on the payment provider's page.
    label: str
    price_egp_minor: int
    price_usd_minor: int
    # When a live group stops taking bookings; recorded courses never close.
    closes_at: datetime | None = None


@dataclass(frozen=True)
class ItemInfo:
    """Display details of what an order bought."""

    slug: str
    # Name of the group; empty for a recorded course.
    name_en: str
    name_ar: str
    course_title_en: str
    course_title_ar: str
    # First day of the group, to tell groups apart in emails.
    starts_on: date | None = None
    timezone: str = "Africa/Cairo"


async def load(session: AsyncSession, item_type: str, item_id: UUID) -> Item:
    """The item with its current price.

    Raises:
        NotFoundError: Unknown, or a recorded course that is not on sale.
    """
    if item_type == "course":
        course = await get_course_on_sale(session, item_id)
        return Item(course.title_en, course.price_egp_minor, course.price_usd_minor)
    # The group's own price wins over the course price.
    cohort = await get_cohort(session, item_id)
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    egp, usd = cohort.price_egp_minor, cohort.price_usd_minor
    return Item(
        f"{course.title_en}: {cohort.name_en}",
        course.price_egp_minor if egp is None else egp,
        course.price_usd_minor if usd is None else usd,
        cohort.booking_closes_at,
    )


async def has_access(session: AsyncSession, item_type: str, item_id: UUID, user_id: UUID) -> bool:
    """Whether the student already has it."""
    check = has_course_access if item_type == "course" else has_cohort_access
    return await check(session, user_id, item_id)


async def reserve(
    session: AsyncSession, item_type: str, item_id: UUID, user_id: UUID, *, late: bool = False
) -> None:
    """Hold a seat; ``late`` is a payment that came after its hold ended."""
    if item_type == "cohort":
        await reserve_seat(session, item_id, user_id=user_id, ignore_closing_time=late)


async def release(session: AsyncSession, item_type: str, item_id: UUID) -> None:
    """Give back the seat of an order that was never paid."""
    if item_type == "cohort":
        await release_seat(session, item_id)


async def grant(session: AsyncSession, order: Order, *, source: str) -> None:
    """Enroll the buyer of a paid order. Safe to repeat."""
    if order.item_type == "course":
        await grant_course_access(
            session,
            user_id=order.user_id,
            course_id=order.item_id,
            source=source,
            order_id=order.id,
        )
        return
    await grant_cohort_access(
        session, user_id=order.user_id, cohort_id=order.item_id, source=source, order_id=order.id
    )
    # Enrolled now: off the waitlist (a seat held for them there goes to the next person).
    await leave_waitlist(session, order.item_id, order.user_id)


async def describe(session: AsyncSession, item_type: str, item_id: UUID) -> ItemInfo | None:
    """Names for pages and emails; None if the item is gone."""
    if item_type == "course":
        found = (await get_courses(session, {item_id})).get(item_id)
        if found is None:
            return None
        return ItemInfo(found.slug, "", "", found.title_en, found.title_ar)
    try:
        cohort = await get_cohort(session, item_id)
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


async def describe_orders(session: AsyncSession, orders: list[Order]) -> dict[UUID, ItemInfo]:
    """Describe the items of many orders (one lookup per distinct item), keyed by item id."""
    out: dict[UUID, ItemInfo] = {}
    for order in orders:
        if order.item_id not in out:
            info = await describe(session, order.item_type, order.item_id)
            if info is not None:
                out[order.item_id] = info
    return out


async def schedule(session: AsyncSession, item_type: str, item_id: UUID) -> list[dict[str, str]]:
    """Lectures for the receipt email; empty for a recorded course."""
    if item_type == "course":
        return []
    return [
        {"title_en": lec.title_en, "title_ar": lec.title_ar, "starts_at": lec.starts_at.isoformat()}
        for lec in await get_schedule(session, item_id)
        if lec.status != "cancelled"
    ]
