"""Buying a place in a course for ages 9 to 17 (#374)."""

import asyncio
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue.models import Job
from edurima.modules.billing.models import Order
from edurima.modules.billing.service import mark_paid
from edurima.modules.catalog.models import Course, YoungProfile
from edurima.modules.cohorts.models import Cohort
from edurima.modules.family import places
from edurima.modules.learning.models import Enrollment
from tests.conftest import requires_db
from tests.modules.test_billing import _buy, _db
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_family import _add, _born, _login
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]  # the fixture, re-used from the waitlist tests


def _young_group(ages: tuple[int, int] = (9, 17), seats: int = 5) -> UUID:
    """An open group of a course for these ages."""
    _, cohort_id = asyncio.run(_make_cohort(seats=seats))

    async def make_young(s: Any) -> None:
        course_id = await s.scalar(select(Cohort.course_id).where(Cohort.id == cohort_id))
        await s.execute(update(Course).where(Course.id == course_id).values(audience="young"))
        s.add(
            YoungProfile(
                tenant_id=DEFAULT_TENANT_ID,
                course_id=course_id,
                subject="programming",
                age_min=ages[0],
                age_max=ages[1],
            )
        )

    _db(make_young)
    return cohort_id


def _enrolled(cohort_id: UUID) -> list[str]:
    """Who has a place in the group."""
    query = select(Enrollment.user_id).where(Enrollment.cohort_id == cohort_id)
    return [str(u) for u in _db(lambda s: s.scalars(query))]


def _jobs(kind: str, key: str, value: str) -> list[dict[str, Any]]:
    """Payloads of the queued emails of one kind."""
    jobs = _db(lambda s: s.scalars(select(Job).where(Job.kind == f"notifications.{kind}")))
    return [j.payload for j in jobs if j.payload.get(key) == value]


def _pay(order_id: str) -> None:
    """The payment arrives."""
    _db(lambda s: mark_paid(s, UUID(order_id), provider_ref=None))


def _reason(response: Any) -> str:
    """Why it was refused."""
    assert response.status_code == 409, response.text
    return response.json().get("reason") or response.json()["code"]  # type: ignore[no-any-return]


# --- The guardian buys -------------------------------------------------------------------------
def test_the_place_is_the_childs_and_the_order_the_guardians(make_student: Any) -> None:
    guardian, device = make_student(), make_student().client
    child, cohort_id = _add(guardian), _young_group()
    order = _buy(guardian.client, cohort_id, student_id=child["id"]).json()
    assert order["student_name"] == "Omar"
    # Asking again returns the same order.
    assert _buy(guardian.client, cohort_id, student_id=child["id"]).json()["id"] == order["id"]
    _pay(order["id"])

    assert _enrolled(cohort_id) == [child["id"]]
    assert guardian.client.get("/me/cohorts").json() == []
    _login(device, child["username"])
    assert [c["id"] for c in device.get("/me/cohorts").json()] == [str(cohort_id)]
    # The order, with its payment, belongs to the payer only.
    assert device.get(f"/orders/{order['id']}").status_code == 404
    [receipt] = _jobs("send_payment_receipt", "email", guardian.email)
    assert receipt["student"] == "Omar"
    # Bought once.
    again = _buy(guardian.client, cohort_id, student_id=child["id"])
    assert again.json()["code"] == "already_enrolled"


def test_two_children_two_orders(make_student: Any) -> None:
    guardian, cohort_id = make_student(), _young_group()
    orders = [
        _buy(guardian.client, cohort_id, student_id=_add(guardian)["id"]).json()["id"]
        for _ in range(2)
    ]
    assert len(set(orders)) == 2


def test_the_server_checks_the_student(make_student: Any) -> None:
    guardian = make_student()
    child = _add(guardian, age=10)
    # Another person's child doesn't exist for this buyer.
    stranger = make_student().client
    assert _buy(stranger, _young_group(), student_id=child["id"]).status_code == 404
    # The age must fit, and the agreement must be in force.
    older = _buy(guardian.client, _young_group((12, 14)), student_id=child["id"])
    assert _reason(older) == "age"
    guardian.client.delete(f"/family/children/{child['id']}/consent")
    stopped = _buy(guardian.client, _young_group(), student_id=child["id"])
    assert _reason(stopped) == "stopped"
    # An adults' course isn't bought for a child, and an adult can't take a young one.
    _, adults = asyncio.run(_make_cohort())
    assert _reason(_buy(guardian.client, adults, student_id=child["id"])) == "adult_course"
    assert _reason(_buy(guardian.client, _young_group())) == "birth_date_needed"


def test_a_birthday_before_the_group_starts_is_enough(
    make_student: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    guardian, cohort_id = make_student(), _young_group((12, 14))
    first_day = _db(lambda s: s.scalar(select(Cohort.starts_on).where(Cohort.id == cohort_id)))
    child = _add(guardian, age=11)
    born = first_day.replace(year=first_day.year - 12, day=min(first_day.day, 28))
    guardian.client.patch(f"/family/children/{child['id']}", json={"birth_date": str(born)})
    assert _buy(guardian.client, cohort_id, student_id=child["id"]).status_code == 201


# --- The student alone ----------------------------------------------------------------------------
def test_under_the_consent_age_the_student_asks(make_student: Any) -> None:
    guardian, device = make_student(), make_student().client
    child, cohort_id = _add(guardian, age=12), _young_group()
    _login(device, child["username"])
    assert _reason(_buy(device, cohort_id)) == "guardian_buys"
    options = device.get(f"/checkout/students?cohort_id={cohort_id}").json()
    assert options["young"] and options["has_guardian"] and options["children"] == []
    assert options["me"]["problem"] == "guardian_buys"

    # Asking twice on one day is one email, to the guardian, with a link for this child.
    for _ in range(2):
        asked = device.post("/checkout/ask-guardian", json={"cohort_id": str(cohort_id)})
        assert asked.status_code == 202
    [mail] = _jobs("send_guardian_request", "email", guardian.email)
    assert mail["student"] == "Omar" and mail["link"].endswith(f"?student={child['id']}")
    # A course for other ages isn't sent on.
    other = {"cohort_id": str(_young_group((15, 17)))}
    assert _reason(device.post("/checkout/ask-guardian", json=other)) == "age"


def test_from_the_consent_age_the_student_buys_alone(make_student: Any) -> None:
    device, cohort_id = make_student().client, _young_group()
    child = _add(make_student(), age=16)
    _login(device, child["username"])
    order = _buy(device, cohort_id).json()
    assert order["student_name"] is None
    _pay(order["id"])
    assert _enrolled(cohort_id) == [child["id"]]
    # A child's account is for the young section only.
    _, adults = asyncio.run(_make_cohort())
    assert _reason(_buy(device, adults)) == "adult_course"


def test_an_own_account_tells_its_age_once(make_student: Any) -> None:
    student, cohort_id = make_student().client, _young_group()
    url = "/me/birth-date"
    assert _reason(student.put(url, json={"birth_date": _born(13)})) == "guardian_buys"
    assert _reason(student.put(url, json={"birth_date": _born(30)})) == "choose_student"
    assert student.put(url, json={"birth_date": _born(16)}).status_code == 204
    assert _reason(student.put(url, json={"birth_date": _born(17)})) == "birth_date_known"
    assert _buy(student, cohort_id).status_code == 201
    # No guardian to ask.
    asked = student.post("/checkout/ask-guardian", json={"cohort_id": str(cohort_id)})
    assert asked.status_code == 400 and asked.json()["reason"] == "no_guardian"


def test_a_grown_up_student_is_too_old(make_student: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    student, cohort_id = make_student().client, _young_group()
    student.put("/me/birth-date", json={"birth_date": _born(17)})
    day = places.today()
    monkeypatch.setattr(places, "today", lambda: day.replace(year=day.year + 1, day=28))
    assert _reason(_buy(student, cohort_id)) == "choose_student"


# --- Both at once, and the waitlist --------------------------------------------------------------
def test_the_student_and_the_guardian_cannot_both_pay(make_student: Any) -> None:
    guardian, device = make_student(), make_student().client
    child, cohort_id = _add(guardian, age=16), _young_group()
    _login(device, child["username"])
    assert _buy(device, cohort_id).status_code == 201
    second = _buy(guardian.client, cohort_id, student_id=child["id"])
    assert _reason(second) == "unpaid_order"
    count = _db(lambda s: s.scalars(select(Order.id).where(Order.item_id == cohort_id)))
    assert len(list(count)) == 1


def test_a_guardian_waits_for_a_seat_for_the_child(make_student: Any) -> None:
    first, guardian = make_student(), make_student()
    taken, child = _add(first), _add(guardian)
    cohort_id = _young_group(seats=1)
    order = _buy(first.client, cohort_id, student_id=taken["id"]).json()

    url = f"/cohorts/{cohort_id}/waitlist"
    mine = f"{url}?student_id={child['id']}"
    # The list is for students too, and only a guardian can act for a child.
    assert _reason(guardian.client.post(url)) == "birth_date_needed"
    assert first.client.post(mine).status_code == 404
    assert guardian.client.post(mine).json()["position"] == 1
    assert guardian.client.get(url).json() is None

    first.client.post(f"/orders/{order['id']}/cancel")
    assert guardian.client.get(mine).json()["status"] == "offered"
    [mail] = _jobs("send_waitlist_offer", "email", guardian.email)
    assert mail["link"].endswith(f"?student={child['id']}")
    # The held seat is used by the order for the child.
    assert _buy(guardian.client, cohort_id, student_id=child["id"]).status_code == 201


def test_options_for_the_checkout_page(make_student: Any, settings: Settings) -> None:
    guardian, cohort_id = make_student(), _young_group((9, 11))
    _add(guardian, full_name="Sara", age=10)
    _add(guardian, full_name="Ali", age=14)
    options = guardian.client.get(f"/checkout/students?cohort_id={cohort_id}").json()
    assert options["me"]["problem"] == "birth_date_needed" and not options["has_guardian"]
    assert [(c["full_name"], c["problem"]) for c in options["children"]] == [
        ("Sara", None),
        ("Ali", "age"),
    ]
    # An adults' course asks nothing.
    _, adults = asyncio.run(_make_cohort())
    plain = guardian.client.get(f"/checkout/students?cohort_id={adults}").json()
    assert not plain["young"] and plain["me"]["problem"] is None and plain["children"] == []
