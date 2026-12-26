"""Asking for a refund from the order's page (#487)."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from edurima.core.config import Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.modules.admin.models import AuditEntry
from edurima.modules.billing.models import Order, RefundRequest
from edurima.modules.billing.refund_policy import (
    CourseWindow,
    live_window,
    promised,
    recorded_inside,
)
from edurima.modules.cohorts.models import CohortSession
from edurima.modules.reports import team
from tests.conftest import AGREED, requires_db
from tests.modules.test_billing import _admin_headers, _db, _student, app_settings, student
from tests.modules.test_refunds import _group, _paid, _refund

__all__ = ["app_settings", "student"]  # borrowed fixtures

FIRST = datetime(2027, 1, 24, 18, tzinfo=UTC)
WHY = {"reason": "The time doesn't suit me any more."}


# --- The rules, without a database ----------------------------------------------------------
def test_a_short_course_ends_its_window_in_the_middle() -> None:
    rule, until = live_window(FIRST, FIRST + timedelta(days=20), "Africa/Cairo")
    assert (rule, until) == ("midpoint", FIRST + timedelta(days=10))


def test_a_long_course_ends_its_window_after_two_whole_weeks() -> None:
    rule, until = live_window(FIRST, FIRST + timedelta(weeks=4), "Africa/Cairo")
    # Midnight in Cairo after the 14th day, 6 February: two hours earlier in UTC.
    assert (rule, until) == ("second_week", datetime(2027, 2, 6, 22, tzinfo=UTC))


@pytest.mark.parametrize(
    ("days", "percent", "inside"),
    [(13, 24, True), (13, 25, False), (14, 0, False)],
)
def test_a_recorded_course_has_two_limits(days: int, percent: int, inside: bool) -> None:
    assert recorded_inside(FIRST, percent, FIRST + timedelta(days=days)) is inside


def test_the_money_for_a_part_of_a_series() -> None:
    def course(inside: bool, price: int) -> CourseWindow:
        return CourseWindow(uuid4(), "workshop", FIRST, inside, None, price)

    assert promised(9000, [course(True, 4000), course(True, 6000)]) == 9000
    # What was paid, minus the single price of the course that stays.
    assert promised(9000, [course(True, 4000), course(False, 6000)]) == 3000
    assert promised(5000, [course(True, 4000), course(False, 6000)]) == 0
    assert promised(9000, [course(False, 4000)]) == 0


# --- Asking and answering -------------------------------------------------------------------
def _lectures(cohort_id: UUID, *starts: datetime) -> None:
    """Give a group these lectures of two hours, and no others."""

    async def write(s: Any) -> None:
        old = await s.scalars(select(CohortSession).where(CohortSession.cohort_id == cohort_id))
        tenant = None
        for row in old:
            tenant = row.tenant_id
            await s.delete(row)
        await s.flush()
        order = await s.scalar(select(Order).where(Order.item_id == cohort_id).limit(1))
        for n, starts_at in enumerate(starts, start=1):
            s.add(
                CohortSession(
                    tenant_id=tenant or order.tenant_id,
                    cohort_id=cohort_id,
                    position=n,
                    title_en=f"L{n}",
                    title_ar=f"م{n}",
                    starts_at=starts_at,
                    duration_minutes=120,
                    room_name=uuid4().hex,
                )
            )

    _db(write)


def _view(client: TestClient, order: dict[str, Any]) -> Any:
    """The refund part of the order's page."""
    return client.get(f"/orders/{order['id']}/refund-request").json()


def _ask(client: TestClient, order: dict[str, Any]) -> Any:
    """Press the button."""
    return client.post(f"/orders/{order['id']}/refund-request", json=WHY)


def _requests(order: dict[str, Any]) -> list[RefundRequest]:
    """The requests of an order, oldest first."""
    query = select(RefundRequest).where(RefundRequest.order_id == UUID(order["id"]))

    async def read(s: Any) -> list[RefundRequest]:
        return list(await s.scalars(query.order_by(RefundRequest.id)))

    return _db(read)  # type: ignore[no-any-return]


def _waiting(client: TestClient, settings: Settings) -> dict[str, Any]:
    """The admin's list of requests, by order id."""
    rows = client.get(
        "/admin/orders?refund_requested=true&limit=100", headers=_admin_headers(settings)
    ).json()
    return {row["id"]: row["refund_request"] for row in rows}


def _decline(client: TestClient, settings: Settings, order: dict[str, Any]) -> Any:
    """Say no."""
    return client.post(
        f"/admin/orders/{order['id']}/refund-request/decline",
        json={"answer": "The course is past its window."},
        headers=_admin_headers(settings),
    )


@requires_db
def test_the_window_when_they_asked_counts_and_the_refund_answers(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    group, _ = _group()
    order = _paid(student, group)
    now = datetime.now(UTC)
    _lectures(group, now + timedelta(days=2), now + timedelta(days=9))
    seen = _view(student, order)
    assert seen["can_ask"] and seen["request"] is None
    assert (seen["policy"]["inside"], seen["policy"]["amount_minor"]) == (
        "all",
        order["amount_minor"],
    )
    assert seen["policy"]["courses"][0]["rule"] == "midpoint"

    # Two clicks, one request; the page then offers to take it back instead.
    assert _ask(student, order).status_code == _ask(student, order).status_code == 204
    assert len(_requests(order)) == 1
    after = _view(student, order)
    assert after["request"]["status"] == "open" and not after["can_ask"]

    # The course ends while the request waits: the admin still sees the old answer.
    _lectures(group, now - timedelta(days=9), now - timedelta(days=2))
    assert _view(student, order)["policy"]["inside"] == "none"
    asked = _waiting(student, app_settings)[order["id"]]
    assert asked["reason"] == WHY["reason"]
    assert (asked["policy"]["inside"], asked["policy"]["amount_minor"]) == (
        "all",
        order["amount_minor"],
    )

    # Recording the refund is the answer.
    done = _refund(student, app_settings, order["id"], order["amount_minor"], group)
    assert done.status_code == 200
    assert _requests(order)[0].status == "refunded"
    assert order["id"] not in _waiting(student, app_settings)
    assert _ask(student, order).json()["reason"] == "nothing_to_refund"


@requires_db
def test_declining_sends_the_reason_and_they_can_ask_again(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    order = _paid(student, _group()[0])
    assert _decline(student, app_settings, order).json()["reason"] == "request_closed"
    before = _db(lambda s: team.waiting(s)).get("refund_requests", 0)
    _ask(student, order)
    assert _db(lambda s: team.waiting(s))["refund_requests"] == before + 1

    assert _decline(student, app_settings, order).status_code == 204
    assert _decline(student, app_settings, order).json()["reason"] == "request_closed"
    shown = _view(student, order)
    assert shown["request"]["status"] == "declined"
    assert shown["request"]["answer"] == "The course is past its window."
    query = select(Job.payload).where(
        Job.kind == "notifications.send_refund_declined",
        Job.payload["order_id"].astext == order["id"],
    )
    assert _db(lambda s: s.scalar(query))["answer"] == "The course is past its window."
    # The audit log says what was decided, without the texts.
    entry = _db(
        lambda s: s.scalar(select(AuditEntry).where(AuditEntry.target_id == UUID(order["id"])))
    )
    assert entry.action == "order.refund_declined"
    assert set(entry.after) == {"inside", "amount_minor"}

    # New facts: they ask again, and then change their mind. Twice is the same as once.
    assert shown["can_ask"] and _ask(student, order).status_code == 204
    for _ in range(2):
        assert student.delete(f"/orders/{order['id']}/refund-request").status_code == 204
    assert [r.status for r in _requests(order)] == ["declined", "withdrawn"]


@requires_db
def test_only_the_payer_of_a_paid_order_asks(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    order = _paid(student, _group()[0])
    path = f"/orders/{order['id']}/refund-request"
    with _student(app_settings) as stranger:
        assert stranger.get(path).status_code == 404
        assert stranger.post(path, json=WHY).status_code == 404
        assert stranger.delete(path).status_code == 404
        decline = f"/admin/orders/{order['id']}/refund-request/decline"
        assert stranger.post(decline, json={"answer": "No, sorry."}).status_code == 403
    assert _requests(order) == []

    unpaid = student.post(
        "/checkout",
        json={"cohort_id": str(_group()[0]), "terms": AGREED},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    assert _view(student, unpaid) == {"can_ask": False, "policy": None, "request": None}
    assert _ask(student, unpaid).json()["reason"] == "nothing_to_refund"


@requires_db
def test_the_texts_are_exported_and_go_with_the_account(student: TestClient) -> None:  # noqa: F811
    order = _paid(student, _group()[0])
    _ask(student, order)
    me = UUID(student.get("/me").json()["id"])
    [row] = _db(lambda s: export_user_data(s, me))["refund_requests"]
    assert (row["order_id"], row["reason"]) == (order["id"], WHY["reason"])
    _db(lambda s: erase_user_data(s, me))
    assert _requests(order) == []
