"""My payments and what a receipt shows (#444)."""

import asyncio
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient

from edurima.core.config import Settings
from edurima.modules.billing import service
from tests.conftest import requires_db
from tests.modules.test_billing import (  # noqa: F401
    _buy,
    _db,
    _student,
    app_settings,
    student,
)
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_family import _add
from tests.modules.test_refunds import _refund
from tests.modules.test_waitlist import make_student  # noqa: F401
from tests.modules.test_young_places import _young_group

pytestmark = requires_db


def _order(client: TestClient) -> dict[str, Any]:
    """A new unpaid order of a new group."""
    _, cohort_id = asyncio.run(_make_cohort())
    order: dict[str, Any] = _buy(client, cohort_id).json()
    return order


def test_the_list_is_the_callers_newest_first(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    ids = [_order(student)["id"] for _ in range(3)]
    other = _student(app_settings)
    theirs = _order(other)["id"]

    rows = student.get("/me/orders").json()
    assert [r["id"] for r in rows] == ids[::-1]
    assert rows[0]["order_number"] == service.order_number(UUID(ids[2]))
    assert rows[0]["item"]["course_title_en"] and rows[0]["status"] == "pending"

    # In pages: ``before`` continues after the last row.
    first = student.get("/me/orders?limit=2").json()
    rest = student.get(f"/me/orders?limit=2&before={first[-1]['id']}").json()
    assert [r["id"] for r in first + rest] == ids[::-1]

    # Starting from somebody else's order shows nothing of theirs.
    assert theirs not in {r["id"] for r in student.get(f"/me/orders?before={theirs}").json()}
    assert [r["id"] for r in other.get("/me/orders").json()] == [theirs]


def test_visitors_have_no_list(app_settings: Settings) -> None:  # noqa: F811
    from edurima.main import create_app

    with TestClient(create_app(app_settings)) as visitor:
        assert visitor.get("/me/orders").status_code == 401


def test_the_receipt_lists_the_money_given_back(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    order_id = _order(student)["id"]
    _db(lambda s: service.mark_paid(s, UUID(order_id), provider_ref=None))
    order = student.get(f"/orders/{order_id}").json()
    assert order["paid_at"] and order["refunds"] == []

    assert _refund(student, app_settings, order_id, 1000).status_code == 200
    [refund] = student.get(f"/orders/{order_id}").json()["refunds"]
    # The amount and the day, not our internal reason or reference.
    assert refund["amount_minor"] == 1000
    assert set(refund) == {"amount_minor", "created_at"}
    assert student.get("/me/orders").json()[0]["refunded_minor"] == 1000


def test_the_guardian_sees_what_they_paid_for_a_child(make_student: Any) -> None:  # noqa: F811
    guardian = make_student()
    child = _add(guardian)
    order = _buy(guardian.client, _young_group(), student_id=child["id"]).json()
    [row] = guardian.client.get("/me/orders").json()
    assert row["id"] == order["id"] and row["student_name"] == child["full_name"]
