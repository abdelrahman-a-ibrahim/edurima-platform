"""What was sold in a range of days (#436): paid, refunded and net.

- A payment counts on the day it was confirmed and a refund on the day it was
  recorded, whenever its order was. Days are Cairo days.
- Currencies are never added together: every line is of one currency.
- A series is a line of its own. It has one price, so there is no true way to
  divide it over its courses.
"""

import csv
import io
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, NamedTuple
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Date, Select, cast, func, literal_column, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from edurima.core.errors import BadRequestError, NotFoundError
from edurima.core.spreadsheet import UTF8_BOM, safe_cell
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.billing import items
from edurima.modules.billing.models import Order, OrderRefund
from edurima.modules.billing.service import order_number
from edurima.modules.catalog import series
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.service import courses_of

ZONE_NAME = "Africa/Cairo"
ZONE = ZoneInfo(ZONE_NAME)
# A year at a time keeps the queries and the file small.
MAX_DAYS = 366

# An order that brought money, also when it was returned later.
SOLD = Order.status.in_(("paid", "refunded"))


class Thing(NamedTuple):
    """What a line is about: a course (all its groups together) or a series."""

    kind: str
    id: UUID


@dataclass
class Money:
    """The sums of one line, in one currency."""

    currency: str
    # Orders paid; a refund doesn't take its order away.
    orders: int = 0
    paid_minor: int = 0
    refunded_minor: int = 0

    @property
    def net_minor(self) -> int:
        """What was kept; below zero when a refund is for an earlier month's order."""
        return self.paid_minor - self.refunded_minor

    def add(self, orders: int, paid: int, refunded: int) -> None:
        """Count one more row."""
        self.orders += orders
        self.paid_minor += paid
        self.refunded_minor += refunded


@dataclass(frozen=True)
class MonthLine:
    """One month (its first day) in one currency."""

    month: date
    money: Money


@dataclass(frozen=True)
class CourseLine:
    """One course or series in one currency; titles are empty when it was deleted."""

    kind: str
    title_en: str
    title_ar: str
    money: Money


@dataclass(frozen=True)
class Report:
    """The whole page."""

    totals: list[Money] = field(default_factory=list)
    months: list[MonthLine] = field(default_factory=list)
    courses: list[CourseLine] = field(default_factory=list)


def bounds(first: date, last: date) -> tuple[datetime, datetime]:
    """The moments a range of Cairo days starts and ends (the end is not included).

    Raises:
        BadRequestError: The days are the wrong way round, or more than a year.
    """
    if last < first or (last - first).days >= MAX_DAYS:
        raise BadRequestError("Choose at most a year, first day first.", reason="sales_range")
    return (
        datetime.combine(first, time.min, ZONE),
        datetime.combine(last + timedelta(days=1), time.min, ZONE),
    )


def _within(
    moment: InstrumentedAttribute[Any], first: date, last: date
) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    """The moment lies in the range."""
    start, end = bounds(first, last)
    return moment >= start, moment < end


def _month(moment: InstrumentedAttribute[Any]) -> ColumnElement[date]:
    """The first day of the Cairo month. Constants, not parameters: it is grouped by."""
    local = func.timezone(literal_column("'Africa/Cairo'"), moment)
    return cast(func.date_trunc(literal_column("'month'"), local), Date)


def _grouped(
    moment: InstrumentedAttribute[Any], count: ColumnElement[int], total: ColumnElement[int]
) -> Select[date, str, UUID, str, int, int]:
    """Counts and sums per month, item and currency."""
    keys = (_month(moment), Order.item_type, Order.item_id, Order.currency)
    return select(*keys, count, total).group_by(*keys)


async def report(session: AsyncSession, first: date, last: date) -> Report:
    """Sums per currency, per month and per course."""
    paid = await session.execute(
        _grouped(Order.paid_at, func.count(), func.sum(Order.amount_minor)).where(
            Order.tenant_id == current_tenant(), SOLD, *_within(Order.paid_at, first, last)
        )
    )
    back = await session.execute(
        _grouped(OrderRefund.created_at, func.count(), func.sum(OrderRefund.amount_minor))
        .join(Order, Order.id == OrderRefund.order_id)
        .where(
            OrderRefund.tenant_id == current_tenant(),
            # A course that closed without money going back is no refund.
            OrderRefund.amount_minor > 0,
            *_within(OrderRefund.created_at, first, last),
        )
    )
    # Every table adds up the same rows, so they always agree with each other.
    rows = [
        (month, kind, item, currency, n, int(total), 0)
        for month, kind, item, currency, n, total in paid
    ]
    rows += [
        (month, kind, item, currency, 0, 0, int(total))
        for month, kind, item, currency, _, total in back
    ]

    course_of = await courses_of(session, {row[2] for row in rows if row[1] == "cohort"})
    totals: dict[str, Money] = {}
    months: dict[tuple[date, str], Money] = {}
    things: dict[tuple[Thing, str], Money] = {}
    for month, item_type, item_id, currency, orders, plus, minus in rows:
        # The groups of a course are one line.
        kind = "series" if item_type == "series" else "course"
        thing = Thing(kind, course_of.get(item_id, item_id))
        totals.setdefault(currency, Money(currency)).add(orders, plus, minus)
        months.setdefault((month, currency), Money(currency)).add(orders, plus, minus)
        things.setdefault((thing, currency), Money(currency)).add(orders, plus, minus)

    titles = await _titles(session, {thing for thing, _ in things})
    lines = [
        CourseLine(thing.kind, *titles.get(thing, ("", "")), money)
        for (thing, _), money in things.items()
    ]
    return Report(
        totals=[totals[key] for key in sorted(totals)],
        months=[MonthLine(key[0], months[key]) for key in sorted(months)],
        # Best sellers first, each currency together.
        courses=sorted(
            lines, key=lambda x: (x.money.currency, -x.money.net_minor, x.title_en, x.kind)
        ),
    )


async def _titles(session: AsyncSession, things: Iterable[Thing]) -> dict[Thing, tuple[str, str]]:
    """English and Arabic titles; what was deleted is missing."""
    ids = defaultdict(set)
    for thing in things:
        ids[thing.kind].add(thing.id)
    found = {
        Thing("course", course.id): (course.title_en, course.title_ar)
        for course in (await get_courses(session, ids["course"])).values()
    }
    for series_id in ids["series"]:
        try:
            info = await series.get_series(session, series_id)
        except NotFoundError:
            continue
        found[Thing("series", series_id)] = (info.title_en, info.title_ar)
    return found


# --- The file for the accountant ------------------------------------------------------------
CSV_HEADINGS = {
    "en": (
        "Date (Cairo)",
        "Type",
        "Order number",
        "Paid by",
        "Course",
        "Group",
        "Currency",
        "Price",
        "Discount",
        "Paid",
        "Refunded",
        "Payment method",
        "Reference",
    ),
    "ar": (
        "التاريخ (بتوقيت القاهرة)",
        "النوع",
        "رقم الطلب",
        "الدافع",
        "الدورة",
        "المجموعة",
        "العملة",
        "السعر",
        "الخصم",
        "المدفوع",
        "المُسترد",
        "طريقة الدفع",
        "المرجع",
    ),
}
CSV_TYPES = {"en": ("Sale", "Refund"), "ar": ("بيع", "استرداد")}


def _amount(minor: int) -> str:
    """Pounds or dollars as a plain number that a spreadsheet can add up."""
    return f"{minor // 100}.{minor % 100:02d}"


async def to_csv(session: AsyncSession, first: date, last: date, locale: str) -> tuple[bytes, int]:
    """One row per payment and per refund in the range, oldest first; and how many.

    Refunds have their own column instead of a minus, and every row its currency.
    No email addresses: the order number is enough to find the person.
    """
    sold = list(
        await session.scalars(
            select(Order).where(
                Order.tenant_id == current_tenant(), SOLD, *_within(Order.paid_at, first, last)
            )
        )
    )
    back = [
        (refund, order)
        for refund, order in await session.execute(
            select(OrderRefund, Order)
            .join(Order, Order.id == OrderRefund.order_id)
            .where(
                OrderRefund.tenant_id == current_tenant(),
                OrderRefund.amount_minor > 0,
                *_within(OrderRefund.created_at, first, last),
            )
        )
    ]
    orders = {o.id: o for o in [*sold, *(order for _, order in back)]}
    names = await _names(session, orders.values(), ar=locale == "ar")
    people = await get_user_contacts(session, {o.user_id for o in orders.values()})

    def row(  # noqa: PLR0913
        moment: datetime, kind: int, order: Order, money: tuple[str, ...], reference: str | None
    ) -> tuple[datetime, list[str]]:
        """One line of the file, with the moment to sort by."""
        person = people.get(order.user_id)
        course, group = names.get((order.item_type, order.item_id), ("", ""))
        return moment, [
            moment.astimezone(ZONE).strftime("%Y-%m-%d %H:%M"),
            CSV_TYPES[locale][kind],
            order_number(order.id),
            safe_cell(person.full_name if person else ""),
            safe_cell(course),
            safe_cell(group),
            order.currency,
            *money,
            order.provider,
            safe_cell(reference or ""),
        ]

    lines = []
    for o in sold:
        assert o.paid_at is not None  # noqa: S101 (the query asked for it)
        off = o.credit_minor + o.discount_minor
        money = (_amount(o.subtotal_minor), _amount(off), _amount(o.amount_minor), "")
        lines.append(row(o.paid_at, 0, o, money, o.customer_reference or o.provider_payment_id))
    for refund, o in back:
        money = ("", "", "", _amount(refund.amount_minor))
        lines.append(row(refund.created_at, 1, o, money, refund.reference))
    lines.sort(key=lambda line: line[0])

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADINGS[locale])
    writer.writerows(cells for _, cells in lines)
    # The mark tells Excel the file is UTF-8, or Arabic would be unreadable.
    return (UTF8_BOM + buffer.getvalue()).encode(), len(lines)


async def _names(
    session: AsyncSession, orders: Iterable[Order], *, ar: bool
) -> dict[tuple[str, UUID], tuple[str, str]]:
    """Course and group of every item, each looked up once."""
    wanted = {(o.item_type, o.item_id) for o in orders}
    titles = await _titles(session, {Thing("series", i) for kind, i in wanted if kind == "series"})
    out = {("series", thing.id): (pair[ar], "") for thing, pair in titles.items()}
    for kind, item_id in wanted:
        if kind == "series":
            continue
        info = await items.describe(session, items.Line(kind, item_id))
        if info is not None:
            title = info.course_title_ar if ar else info.course_title_en
            out[kind, item_id] = (title, info.name_ar if ar else info.name_en)
    return out
