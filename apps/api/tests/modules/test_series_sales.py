"""Buying a full series (#326): price, seats, enrollment and emails."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue.models import Job
from edurima.modules.billing import items, service
from edurima.modules.billing.models import Coupon, Order
from edurima.modules.catalog import series
from edurima.modules.catalog.models import Course, Series, SeriesCourse
from edurima.modules.catalog.series import CoursePlace
from edurima.modules.cohorts.models import Cohort
from edurima.modules.cohorts.service import SoldOutError
from edurima.modules.learning.models import Enrollment
from edurima.modules.notifications.render import render
from tests.conftest import AGREED, requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    app_settings,
    student,
)
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_lessons import _add, _course, _enroll, _lesson

pytestmark = requires_db

PRICE = 400_000


@pytest.fixture(autouse=True)
def _clean() -> None:
    """Start without any series."""
    asyncio.run(_ensure_default_tenant())
    _db(lambda s: s.execute(delete(SeriesCourse)))
    _db(lambda s: s.execute(delete(Series)))


def _group(**extra: Any) -> tuple[UUID, UUID]:
    """An open live group; returns its id and its course."""
    _, cohort_id = asyncio.run(_make_cohort(**extra))
    return cohort_id, _db(
        lambda s: s.scalar(select(Cohort.course_id).where(Cohort.id == cohort_id))
    )


def _recorded() -> UUID:
    """A recorded course on sale."""
    course_id = _course()
    _lesson(course_id, None)
    return course_id


def _series(*courses: UUID) -> str:
    """A published series of these courses."""
    fields = {
        "slug": f"s-{uuid4().hex[:10]}",
        "title_en": "Kubernetes path",
        "title_ar": "مسار Kubernetes",
        "summary_en": "All levels.",
        "summary_ar": "كل المستويات.",
        "price_egp_minor": PRICE,
        "price_usd_minor": 10_000,
    }
    info = _db(lambda s: series.create_series(s, fields))
    _db(lambda s: series.set_courses(s, info.id, [CoursePlace(c) for c in courses]))
    _db(lambda s: series.update_series(s, info.id, {"status": "published"}))
    return str(info.id)


def _buy(client: TestClient, series_id: str, *cohorts: UUID, **extra: Any) -> Any:
    """POST /checkout for a series with a fresh key."""
    return client.post(
        "/checkout",
        json={
            "terms": AGREED,
            "series_id": series_id,
            "cohort_ids": [str(c) for c in cohorts],
            **extra,
        },
        headers={"Idempotency-Key": uuid4().hex},
    )


def _taken(cohort_id: UUID) -> int:
    """Seats taken in a group."""
    taken: int = _db(lambda s: s.scalar(select(Cohort.seats_taken).where(Cohort.id == cohort_id)))
    return taken


def _set_seats(cohort_id: UUID, taken: int, status: str) -> None:
    """Change how full a group is, as other buyers would."""
    change = update(Cohort).where(Cohort.id == cohort_id).values(seats_taken=taken, status=status)
    _db(lambda s: s.execute(change))


def _expire(order_id: UUID) -> None:
    """Let the hold of an order run out."""
    past = datetime.now(UTC) - timedelta(minutes=1)
    _db(lambda s: s.execute(update(Order).where(Order.id == order_id).values(expires_at=past)))
    _db(service.expire_stale_orders)


def _pay(order_id: UUID) -> bool:
    """Confirm a payment."""
    paid: bool = _db(lambda s: service.mark_paid(s, order_id, provider_ref=None))
    return paid


def test_buying_a_series_enrolls_in_everything_once(student: TestClient) -> None:  # noqa: F811
    (one, course_one), (two, course_two) = _group(), _group()
    recorded = _recorded()
    series_id = _series(course_one, recorded, course_two)

    # The price comes from the database; every seat is held at once.
    order = _buy(student, series_id, two, one, amount_minor=1).json()
    assert (order["item_type"], order["amount_minor"]) == ("series", PRICE)
    assert order["item"]["course_title_en"] == "Kubernetes path"
    assert [bool(x["name_en"]) for x in order["item"]["contents"]] == [True, False, True]
    assert (_taken(one), _taken(two)) == (1, 1)
    # Asking again returns the same order.
    assert _buy(student, series_id, one, two).json()["id"] == order["id"]

    order_id = UUID(order["id"])
    assert (_pay(order_id), _pay(order_id)) == (True, False)
    rows = _db(
        lambda s: s.execute(
            select(Enrollment.cohort_id, Enrollment.course_id).where(
                Enrollment.order_id == order_id
            )
        )
    ).all()
    assert {a or b for a, b in rows} == {one, two, recorded} and len(rows) == 3
    assert (_taken(one), _taken(two)) == (1, 1)
    assert _buy(student, series_id, one, two).json()["code"] == "already_enrolled"

    # Later changes to the series don't change the order.
    shorter = [CoursePlace(course_one), CoursePlace(recorded)]
    _db(lambda s: series.set_courses(s, UUID(series_id), shorter))
    assert len(student.get(f"/orders/{order_id}").json()["item"]["contents"]) == 3

    # Both emails list everything, in both languages.
    number = service.order_number(order_id)
    jobs = _db(
        lambda s: s.execute(
            select(Job.kind, Job.payload).where(Job.payload["order_number"].astext == number)
        )
    ).all()
    assert len(jobs) == 2
    for _, payload in jobs:
        assert len(payload["contents"]) == 3
    receipt = next(p for kind, p in jobs if kind.endswith("receipt"))
    assert len(receipt["schedule"]) == 4  # two lectures in each group


def test_all_seats_or_none(student: TestClient) -> None:  # noqa: F811
    open_group, course_one = _group()
    full_group, course_two = _group(seats=1)
    series_id = _series(course_one, course_two)
    _db(lambda s: s.execute(update(Cohort).where(Cohort.id == full_group).values(seats_taken=1)))
    r = _buy(student, series_id, open_group, full_group)
    assert (r.status_code, r.json()["code"]) == (409, "sold_out")
    assert (_taken(open_group), _taken(full_group)) == (0, 1)


def test_the_last_seat_goes_to_one_buyer() -> None:
    (one, _), (last, _) = _group(), _group(seats=1)
    lines = [items.Line("cohort", one), items.Line("cohort", last)]

    def hold(_: int) -> str:
        """One checkout in its own transaction."""
        try:
            _db(lambda s: items.reserve(s, lines, uuid4()))
        except SoldOutError:
            return "sold out"
        return "held"

    with ThreadPoolExecutor(2) as pool:
        results = sorted(pool.map(hold, range(2)))
    assert results == ["held", "sold out"]
    # The one who lost holds nothing in the other group either.
    assert (_taken(one), _taken(last)) == (1, 1)


def test_expiry_releases_every_seat_and_a_late_payment_needs_all_of_them(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    (one, course_one), (two, course_two) = _group(), _group(seats=1)
    order_id = UUID(_buy(student, _series(course_one, course_two), one, two).json()["id"])
    _expire(order_id)
    assert (_taken(one), _taken(two)) == (0, 0)

    # Meanwhile one group filled up: the admin is told, and nothing changes.
    _set_seats(two, 1, "full")
    r = student.post(f"/admin/orders/{order_id}/mark-paid", headers=_admin_headers(app_settings))
    assert (r.status_code, r.json()["code"]) == (409, "sold_out")
    assert _taken(one) == 0
    assert student.get(f"/orders/{order_id}").json()["status"] == "expired"

    # A seat came back: now it works.
    _set_seats(two, 0, "open")
    assert _pay(order_id) is True
    assert (_taken(one), _taken(two)) == (1, 1)


def test_groups_must_match_the_series(student: TestClient) -> None:  # noqa: F811
    (one, course_one), (other, _) = _group(), _group()
    series_id = _series(course_one, _recorded())
    assert _buy(student, series_id).json()["reason"] == "choose_groups"
    assert _buy(student, series_id, one, other).json()["reason"] == "unknown_group"
    assert _buy(student, series_id, uuid4()).json()["reason"] == "unknown_group"
    # Groups are for a series only, and a series off sale doesn't exist.
    assert _buy(student, series_id, one, course_id=str(uuid4())).status_code == 422
    _db(lambda s: series.update_series(s, UUID(series_id), {"status": "archived"}))
    assert _buy(student, series_id, one).status_code == 404


def test_courses_the_student_has_are_left_out(student: TestClient) -> None:  # noqa: F811
    group, live = _group()
    recorded, owned = _recorded(), _recorded()
    _enroll(student, owned)
    order = _buy(student, _series(live, recorded, owned), group).json()
    assert len(order["item"]["contents"]) == 2


def test_no_second_unpaid_order_for_the_same_course(student: TestClient) -> None:  # noqa: F811
    group, live = _group()
    series_id = _series(live, _recorded())

    def buy_seat() -> Any:
        """Buy only the live course."""
        return student.post(
            "/checkout",
            json={"terms": AGREED, "cohort_id": str(group)},
            headers={"Idempotency-Key": uuid4().hex},
        )

    # The series first, then one of its courses.
    order_id = UUID(_buy(student, series_id, group).json()["id"])
    assert buy_seat().json()["code"] == "unpaid_order"
    _expire(order_id)
    # And the other way round.
    assert buy_seat().status_code == 201
    assert _buy(student, series_id, group).json()["code"] == "unpaid_order"
    assert _taken(group) == 1


def test_an_unpaid_order_for_another_group_of_the_course_counts_too(
    student: TestClient,  # noqa: F811
) -> None:
    (one, live), (other, _) = _group(), _group()
    _db(lambda s: s.execute(update(Cohort).where(Cohort.id == other).values(course_id=live)))
    series_id = _series(live, _recorded())

    def buy_seat(cohort_id: UUID) -> Any:
        """Buy only the live course, in this group."""
        return student.post(
            "/checkout",
            json={"terms": AGREED, "cohort_id": str(cohort_id)},
            headers={"Idempotency-Key": uuid4().hex},
        )

    # One group alone, then the series with the other group of the same course.
    alone = buy_seat(one).json()["id"]
    r = _buy(student, series_id, other).json()
    assert (r["code"], r["order_id"]) == ("unpaid_order", alone)
    assert _taken(other) == 0
    # Cancelled: the series can be bought, and then the group alone can't.
    assert student.post(f"/orders/{alone}/cancel").status_code == 200
    in_series = _buy(student, series_id, other).json()["id"]
    assert buy_seat(one).json()["code"] == "unpaid_order"
    # Cancelling a series gives back its seats as well.
    assert student.post(f"/orders/{in_series}/cancel").status_code == 200
    assert (_taken(one), _taken(other)) == (0, 0)


def test_a_coupon_can_be_limited_to_a_series(student: TestClient) -> None:  # noqa: F811
    group, live = _group()
    series_id = _series(live, _recorded())
    code = f"S{uuid4().hex[:8]}"
    _add(
        Coupon(
            tenant_id=DEFAULT_TENANT_ID,
            code=code,
            kind="percent",
            value=10,
            applies_to_item_id=UUID(series_id),
        )
    )
    r = student.post(
        "/checkout",
        json={"terms": AGREED, "cohort_id": str(group), "coupon_code": code},
        headers={"Idempotency-Key": uuid4().hex},
    )
    assert r.json()["reason"] == "not_applicable"
    assert _buy(student, series_id, group, coupon_code=code).json()["amount_minor"] == 360_000


@pytest.mark.parametrize("locale", ["en", "ar"])
@pytest.mark.parametrize("template", ["payment_receipt", "instapay_instructions"])
def test_emails_list_the_courses(locale: str, template: str) -> None:
    context = {
        "name": "Mona",
        "student": "",
        "course_title": "Kubernetes path",
        "cohort_name": "",
        "cohort_starts": "",
        "contents": [
            {"course_title": "K8s Level 1", "cohort_name": "February", "cohort_starts": "7 Feb"},
            {"course_title": "K8s Level 2", "cohort_name": "", "cohort_starts": ""},
        ],
        "order_number": "AB12CD34",
        "amount": "4000",
        "credit": "1500 off",
        "paid_on": "today",
        "link": "https://x",
        "timezone": "Cairo",
        "schedule": [],
        "pay_to": "a@instapay",
        "holder": "",
        "reference_code": "R1",
        "hold_until": "tomorrow",
    }
    subject, html, text = render(template, locale, context)
    assert ("series" in subject) or ("السلسلة" in subject)
    for body in (html, text):
        assert "K8s Level 1" in body and "February" in body and "K8s Level 2" in body
        # What was paid before has its own line in the receipt (#327).
        assert ("1500 off" in body) == (template == "payment_receipt")


# --- Reduced price for students who own some of the courses (#327) -----------------------------
def _own(client: TestClient, price: int, status: str = "paid") -> UUID:
    """A recorded course the student bought alone for ``price``."""
    course_id = _recorded()
    _db(
        lambda s: s.execute(
            update(Course).where(Course.id == course_id).values(price_egp_minor=price)
        )
    )
    order = client.post(
        "/checkout",
        json={"terms": AGREED, "course_id": str(course_id)},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    order_id = UUID(order["id"])
    _pay(order_id)
    if status != "paid":
        _db(lambda s: s.execute(update(Order).where(Order.id == order_id).values(status=status)))
    return course_id


def _quote(client: TestClient, series_id: str) -> tuple[int, int, int]:
    """Price, credit and amount the student is shown."""
    q = client.get(f"/me/series/{series_id}/quote").json()
    return q["price_minor"], q["credit_minor"], q["amount_minor"]


def test_what_was_paid_before_comes_off_the_price(student: TestClient) -> None:  # noqa: F811
    group, live = _group()
    owned, free = _own(student, 150_000), _recorded()
    # A free enrollment is left out of the order, but takes nothing off.
    _enroll(student, free)
    series_id = _series(owned, live, free)
    assert _quote(student, series_id) == (PRICE, 150_000, 250_000)
    order = _buy(student, series_id, group).json()
    assert (order["subtotal_minor"], order["credit_minor"], order["amount_minor"]) == (
        PRICE,
        150_000,
        250_000,
    )
    assert len(order["item"]["contents"]) == 1


def test_a_live_group_bought_alone_counts_too(student: TestClient) -> None:  # noqa: F811
    group, live = _group(price_override=100_000)
    order = student.post(
        "/checkout",
        json={"terms": AGREED, "cohort_id": str(group)},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    # Not before it is paid.
    series_id = _series(live, _recorded())
    assert _quote(student, series_id)[1] == 0
    _pay(UUID(order["id"]))
    assert _quote(student, series_id) == (PRICE, 100_000, 300_000)


def test_refunded_orders_take_nothing_off(student: TestClient) -> None:  # noqa: F811
    owned = _own(student, 150_000, status="refunded")
    assert _quote(student, _series(owned, _recorded())) == (PRICE, 0, PRICE)


def test_the_price_never_goes_below_zero(student: TestClient) -> None:  # noqa: F811
    owned, missing = _own(student, PRICE + 1), _recorded()
    order = _buy(student, _series(owned, missing)).json()
    # Nothing left to pay, so the missing course opens at once.
    assert (order["credit_minor"], order["amount_minor"], order["status"]) == (PRICE, 0, "paid")
    assert student.get(f"/me/courses/{missing}").status_code == 200


def test_a_coupon_applies_to_what_is_left(student: TestClient) -> None:  # noqa: F811
    owned = _own(student, 150_000)
    code = f"S{uuid4().hex[:8]}"
    _add(Coupon(tenant_id=DEFAULT_TENANT_ID, code=code, kind="percent", value=10))
    order = _buy(student, _series(owned, _recorded()), coupon_code=code).json()
    # 400,000 - 150,000 = 250,000, then 10% of that.
    assert (order["credit_minor"], order["discount_minor"], order["amount_minor"]) == (
        150_000,
        25_000,
        225_000,
    )


def test_who_has_everything_cannot_buy_it_again(student: TestClient) -> None:  # noqa: F811
    one, two = _own(student, 1_000), _own(student, 1_000)
    assert _buy(student, _series(one, two)).json()["code"] == "already_enrolled"


def test_a_course_added_later_is_not_part_of_an_old_purchase(
    student: TestClient,  # noqa: F811
) -> None:
    one, two, added = _recorded(), _recorded(), _recorded()
    series_id = _series(one, two)
    _pay(UUID(_buy(student, series_id).json()["id"]))
    places = [CoursePlace(c) for c in (one, two, added)]
    _db(lambda s: series.set_courses(s, UUID(series_id), places))
    # Not given, and not for (almost) nothing through the reduced price either.
    assert student.get(f"/me/courses/{added}").status_code != 200
    assert _buy(student, series_id).json()["code"] == "series_bought"
    assert student.get(f"/me/series/{series_id}/quote").json()["bought"] is True
