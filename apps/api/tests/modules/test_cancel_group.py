"""Calling a live group off (#465): orders, waitlist, emails and the money to return."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.modules.admin.models import AuditEntry
from edurima.modules.billing import cancellations
from edurima.modules.billing.models import Order
from edurima.modules.cohorts.models import Cohort, CohortInstructor, CohortSession
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.reports import team
from tests.conftest import AGREED, requires_db
from tests.modules.test_billing import _admin_headers, _buy, _db, app_settings  # noqa: F401
from tests.modules.test_family import _add as _add_child
from tests.modules.test_places import Desk, _second_group, _status
from tests.modules.test_refunds import _paid, _refund
from tests.modules.test_series_sales import (
    _group,
    _pay,
    _recorded,
    _series,
    _set_seats,
    _taken,
)
from tests.modules.test_waitlist import make_student  # noqa: F401
from tests.modules.test_young_places import _young_group

pytestmark = requires_db

WHY = "Too few students joined.\nWe are sorry."


def _cancel(client: TestClient, settings: Settings, cohort_id: UUID, reason: str = WHY) -> Any:
    """Cancel as an admin."""
    return client.post(
        f"/admin/cohorts/{cohort_id}/cancel",
        json={"reason": reason},
        headers=_admin_headers(settings),
    )


def _left(client: TestClient, settings: Settings, cohort_id: UUID) -> dict[str, Any]:
    """What an admin sees about the cancellation."""
    r = client.get(f"/admin/cohorts/{cohort_id}/cancellation", headers=_admin_headers(settings))
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _emails(cohort_id: UUID) -> dict[str, dict[str, Any]]:
    """The queued emails about this group, by the account they are about."""
    query = select(Job).where(
        Job.kind == "notifications.send_group_cancelled",
        Job.dedupe_key.startswith(f"group-cancelled:{cohort_id}:"),
    )
    return {j.payload["user_id"]: j.payload for j in _db(lambda s: s.scalars(query))}


def _me(client: TestClient) -> str:
    """The account id behind a client."""
    return str(client.get("/me").json()["id"])


def _order_status(order_id: str) -> str:
    """The order's status."""
    query = select(Order.status).where(Order.id == UUID(order_id))
    return str(_db(lambda s: s.scalar(query)))


def test_everybody_hears_once_and_the_money_is_listed(
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    cohort_id, _ = _group()
    payer, late, waiting, guest = (make_student() for _ in range(4))
    order = _paid(payer.client, cohort_id)
    unpaid = _buy(late.client, cohort_id).json()
    guest_id, teacher_id = UUID(_me(guest.client)), UUID(_me(make_student().client))
    desk = Desk(guest.client, app_settings, guest_id)
    assert desk.post(cohort_id=cohort_id).status_code == 204
    limit = _db(lambda s: s.scalar(select(Cohort.seat_limit).where(Cohort.id == cohort_id)))
    _set_seats(cohort_id, limit, "full")
    assert waiting.join(cohort_id).status_code < 300

    async def teach(s: Any) -> None:
        s.add(
            CohortInstructor(tenant_id=DEFAULT_TENANT_ID, cohort_id=cohort_id, user_id=teacher_id)
        )

    _db(teach)

    # First what it means, then the decision.
    before = _left(payer.client, app_settings, cohort_id)
    assert (before["reason"], before["students"], before["unpaid"], before["waiting"]) == (
        "",
        2,
        1,
        1,
    )
    r = _cancel(payer.client, app_settings, cohort_id)
    assert r.status_code == 200, r.text
    after = r.json()
    assert (after["reason"], after["unpaid"], after["waiting"]) == (WHY, 0, 0)
    [place] = after["to_return"]
    assert place["order_id"] == order["id"] and place["left_minor"] == order["amount_minor"]
    assert place["user_id"] == _me(payer.client) and place["payer"] == ""
    assert _status(cohort_id) == "cancelled" and _order_status(unpaid["id"]) == "expired"
    # The unpaid seat is free again; nobody is offered it.
    assert _taken(cohort_id) == limit - 1

    emails = _emails(cohort_id)
    assert {user_id: x["part"] for user_id, x in emails.items()} == {
        _me(payer.client): "paid",
        _me(late.client): "unpaid",
        _me(waiting.client): "waitlist",
        str(guest_id): "free",
        str(teacher_id): "instructor",
    }
    assert emails[_me(late.client)]["order_number"] and not emails[str(guest_id)]["order_number"]

    # The same click again: same answer, no second email, one audit entry.
    assert _cancel(payer.client, app_settings, cohort_id, "Another reason").json() == after
    assert len(_emails(cohort_id)) == 5
    query = select(AuditEntry.after).where(
        AuditEntry.action == "cohort.cancel", AuditEntry.target_id == str(cohort_id)
    )
    assert list(_db(lambda s: s.scalars(query))) == [{"status": "cancelled", "reason": WHY}]

    # The student reads why; the lectures are off.
    [mine] = payer.client.get("/me/cohorts").json()
    assert (mine["status"], mine["cancel_reason"]) == ("cancelled", WHY)
    lectures = select(CohortSession.status).where(CohortSession.cohort_id == cohort_id)
    assert set(_db(lambda s: s.scalars(lectures))) == {"cancelled"}


def test_nobody_gets_in_afterwards(
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    cohort_id, _ = _group()
    student = make_student()
    assert _cancel(student.client, app_settings, cohort_id).status_code == 200
    assert _buy(student.client, cohort_id).status_code == 409
    assert student.join(cohort_id).status_code == 409
    desk = Desk(student.client, app_settings, UUID(_me(student.client)))
    assert desk.post(cohort_id=cohort_id).status_code == 409
    # It doesn't come back either.
    for status in ("draft", "open", "running", "completed"):
        r = student.client.patch(
            f"/admin/cohorts/{cohort_id}",
            json={"status": status},
            headers=_admin_headers(app_settings),
        )
        assert r.status_code in (409, 422), status
    assert _status(cohort_id) == "cancelled"


def test_a_refund_or_a_move_takes_the_place_off_the_list(
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    cohort_id, course_id = _group()
    other = _second_group(course_id)
    refunded, moved, kept = (make_student().client for _ in range(3))
    order = _paid(refunded, cohort_id)
    for client in (moved, kept):
        _paid(client, cohort_id)
    _cancel(kept, app_settings, cohort_id)

    r = _refund(kept, app_settings, order["id"], order["amount_minor"], cohort_id)
    assert r.status_code == 200, r.text
    desk = Desk(moved, app_settings, UUID(_me(moved)))
    r = desk.post("/move", from_cohort_id=cohort_id, to_cohort_id=other)
    assert r.status_code == 204, r.text
    left = _left(kept, app_settings, cohort_id)["to_return"]
    assert [x["user_id"] for x in left] == [_me(kept)]

    # Called off as well after the move: the refund still closes what the order names.
    _cancel(kept, app_settings, other)
    [place] = _left(kept, app_settings, other)["to_return"]
    assert place["item_id"] == str(cohort_id) and place["user_id"] == _me(moved)
    waiting = _db(lambda s: cancellations.list_to_return(s))
    assert {x.place.cohort_id for x in waiting} >= {cohort_id, other}
    # The morning summary counts them.
    assert _db(lambda s: team.waiting(s))["refunds"] == len(waiting)


def test_an_unpaid_series_ends_with_all_its_seats(
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    first, a = _group()
    second, b = _group()
    series_id, client = _series(a, b, _recorded()), make_student().client
    order = client.post(
        "/checkout",
        json={"terms": AGREED, "series_id": series_id, "cohort_ids": [str(first), str(second)]},
        headers={"Idempotency-Key": uuid4().hex},
    )
    assert order.status_code == 201, order.text
    order_id = order.json()["id"]
    r = client.post(f"/orders/{order_id}/payment-reference", json={"reference": "IPN-1"})
    assert r.status_code == 200, r.text
    after = _cancel(client, app_settings, second).json()
    assert _order_status(order_id) == "expired"
    assert (_taken(first), _taken(second)) == (0, 0)
    # They say the money was sent: somebody has to look.
    assert [x["order_id"] for x in after["sent"]] == [order_id] and after["to_return"] == []
    assert _emails(second)[_me(client)]["part"] == "unpaid"


def test_a_guardian_reads_about_the_child(
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    cohort_id, guardian = _young_group(), make_student()
    child = _add_child(guardian)
    r = _buy(guardian.client, cohort_id, student_id=child["id"])
    assert r.status_code == 201, r.text
    _pay(UUID(r.json()["id"]))
    [place] = _cancel(guardian.client, app_settings, cohort_id).json()["to_return"]
    assert place["student"] == child["full_name"] and place["payer"]
    [email] = _emails(cohort_id).values()
    assert (email["part"], email["student"]) == ("paid", child["full_name"])
    assert email["email"] == guardian.client.get("/me").json()["email"]


def test_when_it_cannot_be_cancelled(
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    client = make_student().client
    over, _ = _group()
    _set_seats(over, 0, "completed")
    assert _cancel(client, app_settings, over).json()["reason"] == "group_over"
    live, _ = _group()
    start = update(CohortSession).where(CohortSession.cohort_id == live).values(status="live")
    _db(lambda s: s.execute(start))
    assert _cancel(client, app_settings, live).json()["reason"] == "lecture_live"
    assert _status(live) == "open" and _emails(live) == {}
    # A reason people can read, a group that exists, an admin.
    assert _cancel(client, app_settings, live, "no").status_code == 422
    assert _cancel(client, app_settings, uuid4()).status_code == 404
    for r in (
        client.get(f"/admin/cohorts/{live}/cancellation"),
        client.post(f"/admin/cohorts/{live}/cancel", json={"reason": WHY}),
    ):
        assert r.status_code == 403


@pytest.mark.parametrize("locale", ["en", "ar"])
@pytest.mark.parametrize("part", ["paid", "free", "unpaid", "waitlist", "instructor"])
def test_the_email(monkeypatch: pytest.MonkeyPatch, locale: str, part: str) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    payload = {
        "user_id": str(uuid4()),
        "email": "s@example.com",
        "name": "Sara",
        "locale": locale,
        "student": "",
        "part": part,
        "order_number": "ED-1" if part == "unpaid" else "",
        "course_title": "Kubernetes",
        "cohort_name": "January",
        "reason": "Too few <b>students</b>.\n\nSorry.",
    }
    ctx: JobContext = None  # type: ignore[assignment]
    asyncio.run(handlers.send_group_cancelled(ctx, payload))
    [mail] = mailer.sent
    assert mail.reply_to and "Too few <b>students</b>." in mail.text
    assert "Too few &lt;b&gt;students" in mail.html
    assert ("ED-1" in mail.text) is (part == "unpaid")
    money = "money back" if locale == "en" else "نعيد إليك ثمن"
    assert (money in mail.text) is (part == "paid")
