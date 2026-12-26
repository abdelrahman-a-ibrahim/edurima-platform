"""Refunds recorded by an admin (#421): money, access, seats, email and audit."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.modules.admin.models import AuditEntry
from edurima.modules.billing import refunds, service
from edurima.modules.billing.models import Order, OrderRefund
from edurima.modules.learning.models import Enrollment
from tests.conftest import AGREED, requires_db
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    app_settings,
    student,
)
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_series_sales import (  # noqa: F401
    PRICE,
    _buy,
    _clean,
    _group,
    _own,
    _pay,
    _quote,
    _recorded,
    _series,
    _taken,
)
from tests.modules.test_waitlist import make_student  # noqa: F401

pytestmark = requires_db


def _refund(  # noqa: PLR0913
    client: TestClient,
    settings: Settings,
    order_id: str,
    amount: int,
    *items: UUID | str,
    key: str | None = None,
    **extra: Any,
) -> Any:
    """Record a refund as an admin."""
    return client.post(
        f"/admin/orders/{order_id}/refund",
        json={
            "amount_minor": amount,
            "reason": "window",
            "item_ids": [str(x) for x in items],
            **extra,
        },
        headers={**_admin_headers(settings), "Idempotency-Key": key or uuid4().hex},
    )


def _paid(client: TestClient, cohort_id: UUID) -> dict[str, Any]:
    """A paid order for one seat."""
    order: dict[str, Any] = client.post(
        "/checkout",
        json={"terms": AGREED, "cohort_id": str(cohort_id)},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    _pay(UUID(order["id"]))
    return order


def _open(order_id: str) -> set[UUID]:
    """Groups and courses this order still opens."""
    query = select(Enrollment.cohort_id, Enrollment.course_id).where(
        Enrollment.order_id == UUID(order_id), Enrollment.status == "active"
    )
    return {a or b for a, b in _db(lambda s: s.execute(query)).all()}


def test_a_full_refund_closes_the_course_and_frees_the_seat(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    group, _ = _group()
    order = _paid(student, group)
    assert _open(order["id"]) == {group} and _taken(group) == 1

    key = uuid4().hex
    first = _refund(
        student, app_settings, order["id"], order["amount_minor"], group, key=key, reference=" R1 "
    )
    assert first.json() == {
        "changed": True,
        "status": "refunded",
        "refunded_minor": order["amount_minor"],
    }
    assert _open(order["id"]) == set() and _taken(group) == 0
    # The same click again: nothing more is recorded, and no second seat is freed.
    again = _refund(student, app_settings, order["id"], order["amount_minor"], group, key=key)
    assert again.json()["changed"] is False and _taken(group) == 0
    [row] = _db(
        lambda s: s.scalars(select(OrderRefund).where(OrderRefund.order_id == UUID(order["id"])))
    ).all()
    assert (row.amount_minor, row.reference, row.item_ids) == (order["amount_minor"], "R1", [group])

    # The student sees it, gets one email, and can buy again.
    seen = student.get(f"/orders/{order['id']}").json()
    assert (seen["status"], seen["refunded_minor"]) == ("refunded", order["amount_minor"])
    assert seen["returned_item_ids"] == [str(group)] == [seen["item"]["item_id"]]
    jobs = _db(lambda s: s.scalars(select(Job).where(Job.kind == "notifications.send_refund")))
    [mail] = [j.payload for j in jobs if j.payload["order_id"] == order["id"]]
    assert mail["closed"][0]["cohort_name"] and mail["reference"] == "R1"
    assert _paid(student, group)["id"] != order["id"]

    # One audit entry, with what changed.
    query = select(AuditEntry).where(
        AuditEntry.action == "order.refund", AuditEntry.target_id == order["id"]
    )
    [entry] = _db(lambda s: s.scalars(query)).all()
    assert entry.after["closed"] == [str(group)] and entry.before == {"refunded_minor": 0}


def test_never_more_than_was_paid(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    group, _ = _group()
    order = _paid(student, group)
    amount = order["amount_minor"]
    assert _refund(student, app_settings, order["id"], 1000).json()["status"] == "paid"
    assert _refund(student, app_settings, order["id"], amount).json()["code"] == "refund_too_high"
    # Only money went back: the course stays open.
    assert _open(order["id"]) == {group}
    # Closing can come without money; the rest of the money can still follow later.
    assert _refund(student, app_settings, order["id"], 0, group).json()["status"] == "refunded"
    late = _refund(student, app_settings, order["id"], amount - 1000).json()
    assert late == {"changed": True, "status": "refunded", "refunded_minor": amount}
    assert _refund(student, app_settings, order["id"], 1).status_code == 409


def test_two_admins_at_once_give_it_back_once(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    group, _ = _group()
    order = _paid(student, group)
    order_id = UUID(order["id"])
    whole = refunds.Refund(order["amount_minor"], "window", None, frozenset({group}))

    def refund(_: int) -> str:
        """One admin's click, on its own connection."""
        try:
            _db(lambda s: refunds.record_refund(s, order_id, whole, idempotency_key=uuid4().hex))
        except refunds.RefundTooHighError:
            return "too_high"
        return "done"

    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(refund, range(4))) == ["done", "too_high", "too_high", "too_high"]
    assert _taken(group) == 0


def test_a_series_can_be_returned_in_part(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    (group, live), recorded = _group(), _recorded()
    order = _buy(student, _series(live, recorded), group).json()
    _pay(UUID(order["id"]))

    first = _refund(student, app_settings, order["id"], 100_000, group).json()
    assert first["status"] == "paid" and _open(order["id"]) == {recorded} and _taken(group) == 0
    # A course closes once, and only a course of this order can be closed.
    for item in (group, uuid4()):
        problem = _refund(student, app_settings, order["id"], 0, item)
        assert problem.status_code == 400 and problem.json()["reason"] == "refund_item"
    last = _refund(student, app_settings, order["id"], 50_000, recorded).json()
    assert (last["status"], last["refunded_minor"]) == ("refunded", 150_000)

    # The admin sees both steps, oldest first.
    [row] = student.get(
        "/admin/orders?status=refunded&limit=1", headers=_admin_headers(app_settings)
    ).json()
    assert [r["amount_minor"] for r in row["refunds"]] == [100_000, 50_000]


def test_the_freed_seat_goes_to_who_is_waiting(
    make_student: Any,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    _, group = asyncio.run(_make_cohort(seats=1))
    buyer, waiting = make_student(), make_student()
    order = _paid(buyer.client, group)
    waiting.join(group)
    _refund(buyer.client, app_settings, order["id"], order["amount_minor"], group)
    assert waiting.place(group)["status"] == "offered" and _taken(group) == 1


def test_a_course_from_another_order_stays_open(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    group, _ = _group()
    order = _paid(student, group)
    # Their place now comes from somewhere else (an admin's gift, for example).
    row = select(Enrollment).where(Enrollment.order_id == UUID(order["id"]))

    async def give(s: Any) -> None:
        """Detach the enrollment from the order."""
        (await s.scalar(row)).order_id = None

    _db(give)
    assert _refund(student, app_settings, order["id"], order["amount_minor"], group).is_success
    mine = student.get("/me/cohorts").json()
    assert str(group) in str(mine)


def test_the_series_price_counts_only_money_we_kept(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    owned = _own(student, 150_000)
    series_id = _series(owned, _recorded())
    assert _quote(student, series_id)[1] == 150_000
    order_id = _db(lambda s: s.scalar(select(Order.id).where(Order.item_id == owned)))
    assert _refund(student, app_settings, str(order_id), 50_000).is_success
    assert _quote(student, series_id) == (PRICE, 100_000, PRICE - 100_000)


def test_who_and_what_is_refused(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    group, _ = _group()
    unpaid = student.post(
        "/checkout",
        json={"terms": AGREED, "cohort_id": str(group)},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    assert _refund(student, app_settings, unpaid["id"], 1).json()["code"] == "not_refundable"
    assert _refund(student, app_settings, unpaid["id"], 0).status_code == 422
    assert _refund(student, app_settings, unpaid["id"], -5).status_code == 422
    assert _refund(student, app_settings, str(uuid4()), 5).status_code == 404
    # Students can't refund themselves.
    mine = student.post(
        f"/admin/orders/{unpaid['id']}/refund",
        json={"amount_minor": 5, "reason": "other"},
        headers={"Idempotency-Key": uuid4().hex},
    )
    assert mine.status_code == 403


def test_two_admins_confirm_a_payment_once(
    student: TestClient,  # noqa: F811
) -> None:
    """The order is read again under its lock, so the second admin changes nothing."""
    group, _ = _group()
    order_id = UUID(
        student.post(
            "/checkout",
            json={"terms": AGREED, "cohort_id": str(group)},
            headers={"Idempotency-Key": uuid4().hex},
        ).json()["id"]
    )

    async def late_admin(s: Any) -> bool:
        """Loads the order, then another admin confirms it, then confirms it too."""
        await service.get_order(s, order_id, user_id=None)
        await asyncio.to_thread(_pay, order_id)
        return await service.mark_paid(s, order_id, provider_ref=None)

    assert _db(late_admin) is False
