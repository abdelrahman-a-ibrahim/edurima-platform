"""What can be bought: a seat in a live group, a recorded course (#30), or a series (#326).

The checkout code doesn't care which one it sells: everything that differs
between them (price source, seats, enrollment, texts) is here.

An order is a list of **lines**: seats and recorded courses. A single item is one
line. A series is one line per course the student doesn't have yet, saved with
the order (``OrderItem``) so later changes to the series don't change it.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.billing.models import Order, OrderItem
from edurima.modules.catalog import series
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.service import (
    courses_of,
    get_cohort,
    get_schedule,
    leave_waitlist,
    release_seat,
    reserve_seat,
)
from edurima.modules.learning.lessons import get_course_on_sale
from edurima.modules.learning.service import (
    end_enrollment,
    grant_cohort_access,
    grant_course_access,
    list_own_cohorts,
    list_own_courses,
    owns_cohort,
    owns_course,
)


class SeriesBoughtError(ConflictError):
    """The student bought this series before; courses added later are sold alone (#327)."""

    code = "series_bought"
    title = "You already bought this series"


class Line(NamedTuple):
    """One thing an order gives: a "cohort" (seat) or a "course" (recorded)."""

    item_type: str
    item_id: UUID


@dataclass(frozen=True)
class Item:
    """Something on sale, with the prices the database holds."""

    # Shown on the payment provider's page.
    label: str
    price_egp_minor: int
    price_usd_minor: int
    # When a live group stops taking bookings; recorded courses never close.
    # For a series: the first of its groups to close.
    closes_at: datetime | None = None


@dataclass(frozen=True)
class ItemInfo:
    """Display details of what an order bought."""

    slug: str
    # Name of the group; empty for a recorded course and for a series.
    name_en: str
    name_ar: str
    course_title_en: str
    course_title_ar: str
    # The group or recorded course itself; empty for a series.
    item_id: UUID | None = None
    # First day of the group, to tell groups apart in emails.
    starts_on: date | None = None
    timezone: str = "Africa/Cairo"
    # For ages 9 to 17: its page is in Edurima NextGen (#403).
    young: bool = False
    # The courses of a series order, in order.
    contents: list["ItemInfo"] = field(default_factory=list)


# --- Before the order ------------------------------------------------------------------------
async def _on_sale(session: AsyncSession, series_id: UUID) -> series.SeriesInfo:
    """A series people can buy (anything else looks like it doesn't exist)."""
    info = await series.get_series(session, series_id)
    if not info.on_sale:
        raise NotFoundError("Series not found.")
    return info


async def owned_courses(session: AsyncSession, user_id: UUID) -> set[UUID]:
    """Courses the student already has: recorded ones, and live ones in any group.

    Their own only: what a school lends them (#383) ends with its agreement.
    """
    cohorts = set(await list_own_cohorts(session, user_id))
    return {
        *await list_own_courses(session, user_id),
        *(await courses_of(session, cohorts)).values(),
    }


async def bought_series(session: AsyncSession, series_id: UUID, user_id: UUID) -> bool:
    """Whether the student has a paid order for this series (a refunded one doesn't count)."""
    found = await session.scalar(
        select(Order.id)
        .where(
            Order.tenant_id == current_tenant(),
            Order.user_id == user_id,
            Order.item_type == "series",
            Order.item_id == series_id,
            Order.status == "paid",
        )
        .limit(1)
    )
    return found is not None


async def owned_in_series(session: AsyncSession, series_id: UUID, user_id: UUID) -> list[UUID]:
    """The courses of the series the student already has, in order."""
    owned = await owned_courses(session, user_id)
    info = await series.get_series(session, series_id)
    return [m.course.id for m in info.members if m.course.id in owned]


async def paid_before(session: AsyncSession, series_id: UUID, user_id: UUID, currency: str) -> int:
    """What the student paid, in ``currency``, for courses of the series they still have.

    Only paid orders of a single group or recorded course count, without the part
    given back since (#421). Refunded orders don't, and neither do free or manual
    enrollments, which have no payment.
    """
    owned = await owned_in_series(session, series_id, user_id)
    orders = list(
        await session.scalars(
            select(Order).where(
                Order.tenant_id == current_tenant(),
                Order.user_id == user_id,
                Order.status == "paid",
                Order.item_type != "series",
                # What they paid for their children isn't their own.
                Order.student_id.is_(None),
                Order.currency == currency,
            )
        )
    )
    course_of = await courses_of(session, {o.item_id for o in orders if o.item_type == "cohort"})
    return sum(
        o.amount_minor - o.refunded_minor
        for o in orders
        if course_of.get(o.item_id, o.item_id) in owned
    )


async def plan(
    session: AsyncSession, item_type: str, item_id: UUID, user_id: UUID, cohort_ids: set[UUID]
) -> list[Line]:
    """What this order will give the student; empty if they already have all of it.

    For a series, ``cohort_ids`` must name one group for each live course and
    workshop. Groups of courses the student already has are ignored.

    Raises:
        NotFoundError: A series that is not on sale, or a recorded course in it
            without lessons.
        BadRequestError: A group is missing, unknown, or named twice for a course.
        SeriesBoughtError: They bought the series before.
    """
    if item_type != "series":
        check = owns_course if item_type == "course" else owns_cohort
        return [] if await check(session, user_id, item_id) else [Line(item_type, item_id)]

    info = await _on_sale(session, item_id)
    owned = await owned_courses(session, user_id)
    if all(m.course.id in owned for m in info.members):
        return []
    if await bought_series(session, item_id, user_id):
        raise SeriesBoughtError()
    course_of = await courses_of(session, cohort_ids)
    in_series = {m.course.id for m in info.members}
    if course_of.keys() != cohort_ids or not set(course_of.values()) <= in_series:
        raise BadRequestError("A group is not part of this series.", reason="unknown_group")

    lines = []
    for member in info.members:
        course = member.course
        if course.id in owned:
            continue
        if course.kind == "recorded":
            await get_course_on_sale(session, course.id)
            lines.append(Line("course", course.id))
            continue
        chosen = [cohort for cohort, course_id in course_of.items() if course_id == course.id]
        if len(chosen) != 1:
            raise BadRequestError("Choose one group for each live course.", reason="choose_groups")
        lines.append(Line("cohort", chosen[0]))
    return lines


async def load(session: AsyncSession, item_type: str, item_id: UUID, lines: list[Line]) -> Item:
    """The item with its current price.

    Raises:
        NotFoundError: Unknown, or a recorded course or series that is not on sale.
    """
    if item_type == "course":
        course = await get_course_on_sale(session, item_id)
        return Item(course.title_en, course.price_egp_minor, course.price_usd_minor)
    if item_type == "series":
        info = await _on_sale(session, item_id)
        closing = [
            (await get_cohort(session, line.item_id)).booking_closes_at
            for line in lines
            if line.item_type == "cohort"
        ]
        return Item(
            info.title_en,
            info.price_egp_minor,
            info.price_usd_minor,
            min((c for c in closing if c is not None), default=None),
        )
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


async def is_young(session: AsyncSession, line: Line) -> bool:
    """Whether the course is for ages 9 to 17.

    Raises:
        NotFoundError: Unknown group.
    """
    [course_id] = await starts_on(session, [line])
    return (await get_courses(session, {course_id}))[course_id].audience == "young"


async def course_ids(session: AsyncSession, lines: list[Line]) -> set[UUID]:
    """The courses that ``lines`` give, whichever groups they are in."""
    cohorts = {line.item_id for line in lines if line.item_type == "cohort"}
    return {
        *(line.item_id for line in lines if line.item_type == "course"),
        *(await courses_of(session, cohorts)).values(),
    }


async def starts_on(session: AsyncSession, lines: list[Line]) -> dict[UUID, date | None]:
    """First day of each course in ``lines``; None for a recorded one."""
    found: dict[UUID, date | None] = {}
    for line in lines:
        if line.item_type == "course":
            found[line.item_id] = None
        else:
            cohort = await get_cohort(session, line.item_id)
            found[cohort.course_id] = cohort.starts_on
    return found


# --- The lines of an order -------------------------------------------------------------------
async def remember(session: AsyncSession, order: Order, lines: list[Line]) -> None:
    """Save what a series order contains."""
    session.add_all(
        OrderItem(
            tenant_id=current_tenant(),
            order_id=order.id,
            position=position,
            item_type=line.item_type,
            item_id=line.item_id,
        )
        for position, line in enumerate(lines, start=1)
    )
    await session.flush()


async def contents(session: AsyncSession, order: Order) -> list[Line]:
    """What the order gives, in order."""
    if order.item_type != "series":
        return [Line(order.item_type, order.item_id)]
    rows = await session.scalars(
        select(OrderItem)
        .where(OrderItem.tenant_id == current_tenant(), OrderItem.order_id == order.id)
        .order_by(OrderItem.position)
    )
    return [Line(row.item_type, row.item_id) for row in rows]


def _seats(lines: Iterable[Line]) -> list[UUID]:
    """The groups in ``lines``, always in the same order.

    Two checkouts that lock the same groups in opposite orders would wait for
    each other forever (a deadlock).
    """
    return sorted(line.item_id for line in lines if line.item_type == "cohort")


async def reserve(
    session: AsyncSession, lines: list[Line], user_id: UUID, *, late: bool = False
) -> None:
    """Hold every seat; ``late`` is a payment that came after its hold ended.

    Raises on the first group without a seat; the caller's transaction then
    gives back the ones already taken.
    """
    for cohort_id in _seats(lines):
        await reserve_seat(session, cohort_id, user_id=user_id, ignore_closing_time=late)


async def release(session: AsyncSession, lines: list[Line]) -> None:
    """Give back the seats of an order that was never paid."""
    for cohort_id in _seats(lines):
        await release_seat(session, cohort_id)


async def grant(session: AsyncSession, order: Order, *, source: str) -> None:
    """Enroll the student of a paid order in everything it contains. Safe to repeat."""
    for item_type, item_id in await contents(session, order):
        if item_type == "course":
            await grant_course_access(
                session,
                user_id=order.learner_id,
                course_id=item_id,
                source=source,
                order_id=order.id,
            )
            continue
        await grant_cohort_access(
            session, user_id=order.learner_id, cohort_id=item_id, source=source, order_id=order.id
        )
        # Enrolled now: off the waitlist (a seat held for them there goes to the next person).
        await leave_waitlist(session, item_id, order.learner_id)


async def take_back(session: AsyncSession, order: Order, lines: list[Line]) -> None:
    """Close courses of a paid order and give their seats to the next students (#421).

    Only the enrollment this order made ends: the same course through another
    order or through a class stays open.
    """
    # In the order every checkout locks groups (see ``_seats``).
    for item_type, item_id in sorted(lines, key=lambda line: line.item_id):
        closed = await end_enrollment(session, order_id=order.id, item_id=item_id)
        if item_type == "cohort":
            # The group they are in now, if an admin moved them (#434).
            await release_seat(session, closed or item_id)


# --- Texts -----------------------------------------------------------------------------------
async def describe(session: AsyncSession, line: Line) -> ItemInfo | None:
    """Names of one group or recorded course; None if it is gone."""
    if line.item_type == "course":
        found = (await get_courses(session, {line.item_id})).get(line.item_id)
        if found is None:
            return None
        young = found.audience == "young"
        return ItemInfo(
            found.slug, "", "", found.title_en, found.title_ar, item_id=line.item_id, young=young
        )
    try:
        cohort = await get_cohort(session, line.item_id)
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
        item_id=line.item_id,
        starts_on=cohort.starts_on,
        timezone=cohort.timezone,
        young=course.audience == "young",
    )


async def describe_orders(session: AsyncSession, orders: list[Order]) -> dict[UUID, ItemInfo]:
    """Names for pages and emails, keyed by order id; orders whose item is gone are missing."""
    # One lookup per distinct group or course, however many orders share it.
    known: dict[Line, ItemInfo | None] = {}
    out: dict[UUID, ItemInfo] = {}
    for order in orders:
        parts = []
        for line in await contents(session, order):
            if line not in known:
                known[line] = await describe(session, line)
            if (part := known[line]) is not None:
                parts.append(part)
        if order.item_type != "series":
            if parts:
                out[order.id] = parts[0]
            continue
        try:
            info = await series.get_series(session, order.item_id)
        except NotFoundError:
            continue
        # Times in emails use the zone of the first group.
        zone = next((p.timezone for p in parts if p.starts_on), "Africa/Cairo")
        out[order.id] = ItemInfo(
            info.slug, "", "", info.title_en, info.title_ar, timezone=zone, contents=parts
        )
    return out


async def schedule(session: AsyncSession, order: Order) -> list[dict[str, str]]:
    """Lectures for the receipt email, by date; empty for recorded courses."""
    rows = []
    for cohort_id in _seats(await contents(session, order)):
        # A series has lectures of several courses, so each one names its course.
        en = ar = ""
        if order.item_type == "series" and (
            info := await describe(session, Line("cohort", cohort_id))
        ):
            en, ar = f"{info.course_title_en}: ", f"{info.course_title_ar}: "
        rows += [
            {
                "title_en": en + lecture.title_en,
                "title_ar": ar + lecture.title_ar,
                "starts_at": lecture.starts_at.isoformat(),
            }
            for lecture in await get_schedule(session, cohort_id)
            if lecture.status != "cancelled"
        ]
    return sorted(rows, key=lambda row: row["starts_at"])
