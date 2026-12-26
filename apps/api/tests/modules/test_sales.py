"""The sales report and its file (#436)."""

import csv
import io
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.billing import sales
from edurima.modules.billing.models import Order, OrderRefund
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import Cohort
from tests.conftest import AGREED, requires_db
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    app_settings,
    student,
)
from tests.modules.test_refunds import _paid, _refund
from tests.modules.test_series_sales import _group

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _no_orders() -> None:
    """The report counts everything, so move what other tests sold out of the way."""
    past = datetime(2001, 1, 1, tzinfo=UTC)
    paid = update(Order).where(Order.paid_at.is_not(None))
    _db(lambda s: s.execute(paid.values(paid_at=past)))
    _db(lambda s: s.execute(update(OrderRefund).values(created_at=past)))


def _get(client: TestClient, settings: Settings, first: str, last: str) -> Any:
    """The report as an admin."""
    url = f"/admin/sales?from={first}&to={last}"
    return client.get(url, headers=_admin_headers(settings))


def _file(client: TestClient, settings: Settings, first: str, last: str, **query: str) -> Any:
    """The file as an admin: the answer and its rows."""
    r = client.get(
        "/admin/sales.csv",
        params={"from": first, "to": last, **query},
        headers=_admin_headers(settings),
    )
    return r, list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))


def _sell(client: TestClient, paid_at: datetime, **values: Any) -> tuple[dict[str, Any], UUID]:
    """A paid order with its day changed; the order and its group."""
    group, _ = _group()
    order = _paid(client, group)
    query = update(Order).where(Order.id == UUID(order["id"]))
    _db(lambda s: s.execute(query.values(paid_at=paid_at, **values)))
    return order, group


def _date_refund(order_id: str, moment: datetime) -> None:
    """Change the day of an order's refunds."""
    query = update(OrderRefund).where(OrderRefund.order_id == UUID(order_id))
    _db(lambda s: s.execute(query.values(created_at=moment)))


def test_each_sum_is_on_its_own_day_in_cairo(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    # 22:30 UTC on 31 January is 1 February in Cairo.
    late, _ = _sell(student, datetime(2027, 1, 31, 22, 30, tzinfo=UTC))
    early, group = _sell(student, datetime(2027, 1, 31, 21, 30, tzinfo=UTC))
    amount = late["amount_minor"]
    assert amount == early["amount_minor"] > 0
    # Paid in January, given back in March, the course closed with it.
    _refund(student, app_settings, early["id"], amount, group)
    _date_refund(early["id"], datetime(2027, 3, 1, 9, tzinfo=UTC))

    months = _get(student, app_settings, "2027-01-01", "2027-12-31").json()["months"]
    assert [
        (m["month"], m["orders"], m["paid_minor"], m["refunded_minor"], m["net_minor"])
        for m in months
    ] == [
        ("2027-01-01", 1, amount, 0, amount),
        ("2027-02-01", 1, amount, 0, amount),
        ("2027-03-01", 0, 0, amount, -amount),
    ]
    # The last day is included, and the day after it isn't.
    january = _get(student, app_settings, "2027-01-31", "2027-01-31").json()
    assert [t["paid_minor"] for t in january["totals"]] == [amount]
    assert january["totals"][0]["refunded_minor"] == 0
    march = _get(student, app_settings, "2027-03-01", "2027-03-01").json()
    assert march["totals"][0]["net_minor"] == -amount


def test_currencies_stay_apart_and_groups_of_a_course_come_together(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    noon = datetime(2027, 5, 10, 10, tzinfo=UTC)
    first, group = _sell(student, noon)
    dollars = {"currency": "USD", "subtotal_minor": 9900, "amount_minor": 9900}
    _sell(student, noon, **{**dollars, "credit_minor": 0, "discount_minor": 0})
    # Another group of the first course.
    other, other_group = _sell(student, noon)
    course = _db(lambda s: s.scalar(select(Cohort.course_id).where(Cohort.id == group)))
    move = update(Cohort).where(Cohort.id == other_group).values(course_id=course)
    _db(lambda s: s.execute(move))

    found = _get(student, app_settings, "2027-05-01", "2027-05-31").json()
    egp = first["amount_minor"] + other["amount_minor"]
    assert [(t["currency"], t["orders"], t["net_minor"]) for t in found["totals"]] == [
        ("EGP", 2, egp),
        ("USD", 1, 9900),
    ]
    title = _db(lambda s: s.scalar(select(Course.title_en).where(Course.id == course)))
    assert [(c["title_en"], c["currency"], c["orders"]) for c in found["courses"]][0] == (
        title,
        "EGP",
        2,
    )
    # Every table adds up to the same.
    for table in ("months", "courses"):
        assert sum(x["net_minor"] for x in found[table] if x["currency"] == "EGP") == egp


def test_what_is_no_sale(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    group, _ = _group()
    # Not paid yet.
    student.post(
        "/checkout",
        json={"terms": AGREED, "cohort_id": str(group)},
        headers={"Idempotency-Key": uuid4().hex},
    )
    # A course that closed without money going back is no refund.
    order, sold = _sell(student, datetime(2027, 6, 1, 10, tzinfo=UTC))
    _refund(student, app_settings, order["id"], 0, sold)
    _date_refund(order["id"], datetime(2027, 6, 2, 10, tzinfo=UTC))
    found = _get(student, app_settings, "2027-06-01", "2027-06-30").json()
    [total] = found["totals"]
    # The money was kept, so the order still counts.
    assert (total["orders"], total["net_minor"]) == (1, order["amount_minor"])
    assert len(_file(student, app_settings, "2027-06-01", "2027-06-30")[1]) == 2


def test_the_file_matches_the_report_and_is_safe_to_open(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    order, group = _sell(
        student, datetime(2027, 7, 1, 21, 30, tzinfo=UTC), customer_reference="+20100"
    )
    amount = order["amount_minor"]
    _refund(student, app_settings, order["id"], 12_345, reference="=HYPERLINK(1)")
    _date_refund(order["id"], datetime(2027, 7, 3, 9, tzinfo=UTC))
    owner = select(Order.user_id).where(Order.id == UUID(order["id"])).scalar_subquery()
    rename = update(User).where(User.id == owner).values(full_name="=cmd|' /C calc'!A0")
    _db(lambda s: s.execute(rename.execution_options(synchronize_session=False)))

    r, rows = _file(student, app_settings, "2027-07-01", "2027-07-31")
    assert r.headers["content-disposition"].endswith('"edurima-sales-2027-07-01-2027-07-31.csv"')
    head, sale, refund = rows
    line = dict(zip(head, sale, strict=True))
    # Summer time: 21:30 UTC is after midnight in Cairo.
    assert line["Date (Cairo)"] == "2027-07-02 00:30"
    assert line["Order number"] == UUID(order["id"]).hex[-8:].upper()
    assert line["Paid by"].startswith("'=cmd") and line["Reference"] == "'+20100"
    assert (float(line["Paid"]) * 100, line["Refunded"]) == (amount, "")
    assert float(line["Price"]) - float(line["Discount"]) == float(line["Paid"])
    back = dict(zip(head, refund, strict=True))
    assert (back["Type"], back["Paid"], back["Refunded"]) == ("Refund", "", "123.45")
    assert back["Reference"] == "'=HYPERLINK(1)"
    assert "@" not in r.text  # no email addresses

    arabic = _file(student, app_settings, "2027-07-01", "2027-07-31", locale="ar")[1]
    assert [row[1] for row in arabic] == ["النوع", "بيع", "استرداد"]
    # Both downloads are in the audit log.
    query = select(AuditEntry).where(AuditEntry.action == "sales.export")
    entries = _db(lambda s: s.scalars(query.order_by(AuditEntry.id.desc()).limit(2))).all()
    assert [e.after for e in entries] == [
        {"from": "2027-07-01", "to": "2027-07-31", "rows": 2},
    ] * 2


def test_who_and_which_days(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    for path in ("sales", "sales.csv"):
        assert student.get(f"/admin/{path}?from=2027-01-01&to=2027-01-02").status_code == 403
        for days in ("from=2027-01-02&to=2027-01-01", "from=2026-01-01&to=2027-01-02"):
            r = student.get(f"/admin/{path}?{days}", headers=_admin_headers(app_settings))
            assert (r.status_code, r.json()["reason"]) == (400, "sales_range")
    # A leap year fits.
    assert _get(student, app_settings, "2028-01-01", "2028-12-31").status_code == 200
    # Nothing sold: an empty report, and a file with its headings.
    empty = _get(student, app_settings, "2020-01-01", "2020-01-31").json()
    assert empty == {"totals": [], "months": [], "courses": []}
    assert len(_file(student, app_settings, "2020-01-01", "2020-01-31")[1]) == 1


def test_the_day_the_clocks_change() -> None:
    """Cairo's summer time starts at midnight: that day has 23 hours, and none is lost."""
    before = sales.bounds(date(2027, 4, 29), date(2027, 4, 29))
    after = sales.bounds(date(2027, 4, 30), date(2027, 4, 30))
    assert before[1].astimezone(UTC) == after[0].astimezone(UTC)
    assert (after[1].astimezone(UTC) - after[0].astimezone(UTC)).total_seconds() == 23 * 3600
