"""What the refund policy says about one order (#487).

The rules are the public text at ``/legal/refunds`` (``content/legal`` in the web
app): change both together. This only informs the student and the admin; a person
decides, and may give back more than the policy promises.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import NotFoundError
from edurima.modules.billing import items
from edurima.modules.billing.models import Order
from edurima.modules.billing.refunds import of_orders, returned_items
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.pricing import price_now
from edurima.modules.cohorts.service import get_cohort, get_schedule
from edurima.modules.learning.progress import course_view
from edurima.modules.learning.service import groups_of_order

# From this length on, a live course is refunded until the end of its second week.
LONG_COURSE = timedelta(weeks=4)
SECOND_WEEK = timedelta(days=14)
# A recorded course: this long after the payment, and below this share completed.
RECORDED_DAYS = timedelta(days=14)
RECORDED_PERCENT = 25

Rule = Literal["midpoint", "second_week", "workshop", "recorded", "cancelled", "not_scheduled"]


@dataclass(frozen=True)
class CourseWindow:
    """The window of one course of the order."""

    item_id: UUID
    rule: Rule
    # The first moment outside the window; None when it has no end.
    until: datetime | None
    inside: bool
    # How much of a recorded course is complete.
    percent: int | None
    # What this course costs alone now, in the currency of the order.
    price_minor: int


@dataclass(frozen=True)
class Verdict:
    """The policy applied to the courses the order still opens."""

    # Every course, only some, or none is within its window.
    inside: Literal["all", "some", "none"]
    # What the policy promises to give back, never more than what is left.
    amount_minor: int
    courses: list[CourseWindow]


def live_window(
    first: datetime, last_end: datetime, zone: str
) -> tuple[Literal["midpoint", "second_week"], datetime]:
    """Until when a live course can be returned in full.

    Shorter than 4 weeks: until the middle of its schedule. Longer: until the end
    of its second week, a full day in the group's time zone.
    """
    if last_end - first < LONG_COURSE:
        return "midpoint", first + (last_end - first) / 2
    local = ZoneInfo(zone)
    day = first.astimezone(local).date() + SECOND_WEEK
    return "second_week", datetime.combine(day, time(), local).astimezone(UTC)


def recorded_inside(paid_at: datetime, percent: int, now: datetime) -> bool:
    """Whether a recorded course can still be returned."""
    return now < paid_at + RECORDED_DAYS and percent < RECORDED_PERCENT


async def _group(
    session: AsyncSession, item_id: UUID, group_id: UUID, currency: str, now: datetime
) -> CourseWindow:
    """The window of a group; ``group_id`` is another one after a move (#434)."""
    cohort = await get_cohort(session, group_id)
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    price = price_now(cohort, course, now)
    cost = price.egp_minor if currency == "EGP" else price.usd_minor
    # We called it off: the money goes back whenever they ask.
    if cohort.status == "cancelled":
        return CourseWindow(item_id, "cancelled", None, True, None, cost)
    lectures = [s for s in await get_schedule(session, group_id) if s.status != "cancelled"]
    if not lectures:
        return CourseWindow(item_id, "not_scheduled", None, True, None, cost)
    first = min(s.starts_at for s in lectures)
    last_end = max(s.starts_at + timedelta(minutes=s.duration_minutes) for s in lectures)
    rule: Rule
    if course.kind == "workshop":
        rule, until = "workshop", first
    else:
        rule, until = live_window(first, last_end, cohort.timezone)
    return CourseWindow(item_id, rule, until, now < until, None, cost)


async def _recorded(
    session: AsyncSession, order: Order, item_id: UUID, now: datetime
) -> CourseWindow:
    """The window of a recorded course."""
    course = (await get_courses(session, {item_id})).get(item_id)
    if course is None:
        raise NotFoundError("Course not found.")
    paid_at = order.paid_at or order.created_at
    percent = (await course_view(session, course, order.learner_id)).percent
    cost = course.price_egp_minor if order.currency == "EGP" else course.price_usd_minor
    inside = recorded_inside(paid_at, percent, now)
    return CourseWindow(item_id, "recorded", paid_at + RECORDED_DAYS, inside, percent, cost)


def promised(paid_left: int, courses: list[CourseWindow]) -> int:
    """The money the policy promises for these courses.

    All within their windows: everything that is left. Only some of a series:
    what was paid minus the single price of the courses that stay, if anything is left.
    """
    if not any(c.inside for c in courses):
        return 0
    return max(0, paid_left - sum(c.price_minor for c in courses if not c.inside))


async def verdict(session: AsyncSession, order: Order, now: datetime | None = None) -> Verdict:
    """What the policy says about ``order`` at this moment."""
    now = now or datetime.now(UTC)
    returned = returned_items((await of_orders(session, {order.id}))[order.id])
    moved = await groups_of_order(session, order.id)
    courses = []
    for item_type, item_id in await items.contents(session, order):
        if item_id in returned:
            continue
        courses.append(
            await _recorded(session, order, item_id, now)
            if item_type == "course"
            else await _group(session, item_id, moved.get(item_id, item_id), order.currency, now)
        )
    inside = [c.inside for c in courses]
    return Verdict(
        "none" if not any(inside) else "all" if all(inside) else "some",
        promised(order.amount_minor - order.refunded_minor, courses),
        courses,
    )
