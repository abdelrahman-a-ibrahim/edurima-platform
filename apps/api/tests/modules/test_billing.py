"""Checkout, InstaPay, admin confirmation, coupons, expiry (#96-#100, #105, #107)."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue.models import Job
from edurima.core.queue.periodic import PeriodicRunner
from edurima.core.queue.registry import PeriodicTask
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.main import create_app
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.billing import service
from edurima.modules.billing.handlers import sample_order_metrics
from edurima.modules.billing.models import Coupon, Order
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.learning.models import Enrollment
from tests.conftest import AGREED, TEST_DATABASE_URL, requires_db
from tests.modules.test_auth import _email, _ensure_default_tenant, _login, _signup_and_verify
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


def _db(coro_fn: Any) -> Any:
    """Run ``coro_fn(session)`` in a committed transaction inside the default tenant."""

    async def run() -> Any:
        engine = create_async_engine(TEST_DATABASE_URL)
        token = set_current_tenant(DEFAULT_TENANT_ID)
        try:
            async with async_sessionmaker(engine, expire_on_commit=False)() as s, s.begin():
                return await coro_fn(s)
        finally:
            reset_current_tenant(token)
            await engine.dispose()

    return asyncio.run(run())


@pytest.fixture
def app_settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None}
    )


def _student(app_settings: Settings) -> TestClient:
    """A logged-in, verified student client (CSRF header preset)."""
    asyncio.run(_ensure_default_tenant())
    client = TestClient(create_app(app_settings))
    client.__enter__()
    email = _email()
    _signup_and_verify(client, email)
    _login(client, email)
    client.headers["X-CSRF-Token"] = client.cookies.get("edurima_csrf") or ""
    return client


@pytest.fixture
def student(app_settings: Settings) -> Iterator[TestClient]:
    client = _student(app_settings)
    yield client
    client.__exit__(None, None, None)


def _admin_headers(app_settings: Settings) -> dict[str, str]:
    token = issue_access_token(
        app_settings,
        user_id=uuid4(),
        tenant_id=DEFAULT_TENANT_ID,
        role="admin",
        session_id=uuid4(),
        mfa=True,
    )
    return {"Authorization": f"Bearer {token}"}


def _buy(client: TestClient, cohort_id: UUID, key: str | None = None, **body: Any) -> Any:
    return client.post(
        "/checkout",
        json={"terms": AGREED, "cohort_id": str(cohort_id), **body},
        headers={"Idempotency-Key": key or uuid4().hex},
    )


def test_checkout_holds_a_seat_with_server_side_price(student: TestClient) -> None:
    slug, cohort_id = asyncio.run(_make_cohort(seats=5))
    r = _buy(student, cohort_id, amount_minor=1)  # a client-sent amount is ignored
    assert r.status_code == 201
    order = r.json()
    assert order["status"] == "pending" and order["amount_minor"] == 500000
    instructions = order["payment"]["instructions"]
    assert instructions["method"] == "instapay" and instructions["reference_code"].startswith(
        "EDU-"
    )
    # The seat is held while the order is pending.
    assert student.get(f"/catalog/cohorts/{slug}").json()["seats_left"] in (4, 5)  # cache-tolerant
    assert (
        _db(lambda s: s.scalar(select(Order.status).where(Order.id == UUID(order["id"]))))
        == "pending"
    )


def test_retries_and_repeat_checkouts_never_take_a_second_seat(student: TestClient) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=5))
    first = _buy(student, cohort_id, key="same-key-12345").json()
    retry = _buy(student, cohort_id, key="same-key-12345").json()
    other_key = _buy(student, cohort_id).json()
    assert first["id"] == retry["id"] == other_key["id"]


def test_cancel_releases_the_seat_once(student: TestClient, app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=1))

    def seats() -> int:
        """Seats taken in the group right now."""
        taken: int = _db(
            lambda s: s.scalar(select(Cohort.seats_taken).where(Cohort.id == cohort_id))
        )
        return taken

    order = _buy(student, cohort_id).json()
    url = f"/orders/{order['id']}/cancel"
    assert order["can_cancel"] is True and seats() == 1
    # Someone else's order looks like it doesn't exist.
    other = _student(app_settings)
    assert other.post(url).status_code == 404

    first = student.post(url).json()
    assert (first["status"], first["can_cancel"], seats()) == ("expired", False, 0)
    # The seat is on sale again, and a second click must not release it from its new owner.
    assert _buy(other, cohort_id).status_code == 201
    assert student.post(url).status_code == 200 and seats() == 1
    other.__exit__(None, None, None)


def test_cancel_then_book_again_is_a_new_order(student: TestClient) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=5))
    old = _buy(student, cohort_id).json()["id"]
    student.post(f"/orders/{old}/cancel")
    new = _buy(student, cohort_id).json()
    assert new["id"] != old and new["status"] == "pending"


def test_no_cancel_once_money_may_be_on_its_way(
    student: TestClient, app_settings: Settings
) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=5))
    order_id = _buy(student, cohort_id).json()["id"]
    sent = student.post(f"/orders/{order_id}/payment-reference", json={"reference": "TX-998877"})
    assert sent.json()["can_cancel"] is False
    r = student.post(f"/orders/{order_id}/cancel")
    assert (r.status_code, r.json()["code"]) == (409, "payment_started")
    # A paid order can't be cancelled either.
    admin = _admin_headers(app_settings)
    assert student.post(f"/admin/orders/{order_id}/mark-paid", headers=admin).status_code == 200
    r = student.post(f"/orders/{order_id}/cancel")
    assert (r.status_code, r.json()["code"]) == (409, "invalid_order_transition")


def test_money_that_arrives_after_a_cancel_is_not_lost(
    student: TestClient, app_settings: Settings
) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=5))
    order_id = _buy(student, cohort_id).json()["id"]
    student.post(f"/orders/{order_id}/cancel")
    admin = _admin_headers(app_settings)
    assert student.post(f"/admin/orders/{order_id}/mark-paid", headers=admin).status_code == 200
    assert student.get(f"/orders/{order_id}").json()["status"] == "paid"


def test_idempotency_key_is_required(student: TestClient) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    r = student.post("/checkout", json={"terms": AGREED, "cohort_id": str(cohort_id)})
    assert r.status_code == 422


def test_percent_coupon_and_invalid_coupon(student: TestClient) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    code = f"EARLY{uuid4().hex[:6]}"

    async def add_coupon(s: Any) -> None:
        s.add(Coupon(tenant_id=DEFAULT_TENANT_ID, code=code, kind="percent", value=20))

    _db(add_coupon)
    assert _buy(student, cohort_id, coupon_code="NOPE").json()["reason"] == "not_found"
    order = _buy(student, cohort_id, coupon_code=code.lower()).json()  # codes are case-insensitive
    assert (order["discount_minor"], order["amount_minor"]) == (100000, 400000)


def test_admin_confirms_instapay_and_student_is_enrolled(
    student: TestClient, app_settings: Settings
) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    order_id = _buy(student, cohort_id).json()["id"]
    # The student submits the transfer reference from their banking app.
    r = student.post(f"/orders/{order_id}/payment-reference", json={"reference": "IPN-98765"})
    assert r.json()["customer_reference"] == "IPN-98765"
    # The order says what was bought, so the order page can show it.
    item = student.get(f"/orders/{order_id}").json()["item"]
    assert item["slug"] and item["course_title_en"] and item["name_ar"]

    # Students can't confirm payments; admins can, exactly once.
    assert student.post(f"/admin/orders/{order_id}/mark-paid").status_code == 403
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as admin:
        number = order_id.replace("-", "")[-8:].upper()
        found = admin.get(f"/admin/orders?order_number={number}", headers=headers).json()
        assert [o["id"] for o in found] == [order_id]
        row = found[0]
        # The queue row says who paid, for what, and the reference to match.
        assert row["customer_email"] and row["item"]["slug"] and row["order_number"]
        assert row["customer_reference"] == "IPN-98765"
        first = admin.post(f"/admin/orders/{order_id}/mark-paid", headers=headers)
        again = admin.post(f"/admin/orders/{order_id}/mark-paid", headers=headers)
    assert first.json() == {"changed": True, "status": "paid"}
    assert again.json() == {"changed": False, "status": "paid"}

    # Checkout queued the InstaPay instructions email once (#110).
    instructions = _db(
        lambda s: s.scalars(
            select(Job.payload).where(
                Job.kind == "notifications.send_instapay_instructions",
                Job.payload["order_id"].astext == order_id,
            )
        )
    )
    rows = list(instructions)
    assert len(rows) == 1 and rows[0]["reference_code"].startswith("EDU-")

    # Exactly one receipt email is queued, even though "paid" was confirmed twice.
    receipts = _db(
        lambda s: s.scalars(
            select(Job.payload).where(
                Job.kind == "notifications.send_payment_receipt",
                Job.payload["order_number"].astext == order_id.replace("-", "")[-8:].upper(),
            )
        )
    )
    receipt_rows = list(receipts)
    assert len(receipt_rows) == 1
    # The receipt doubles as the welcome: it carries the lecture schedule.
    assert receipt_rows[0]["schedule"] and receipt_rows[0]["timezone"]

    # Exactly one active enrollment, and buying again is refused.
    count = _db(
        lambda s: s.scalar(
            select(Enrollment.id).where(
                Enrollment.cohort_id == cohort_id, Enrollment.status == "active"
            )
        )
    )
    assert count is not None
    assert _buy(student, cohort_id).json()["code"] == "already_enrolled"


def test_last_seat_held_means_sold_out_for_others(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=1))
    a, b = _student(app_settings), _student(app_settings)
    assert _buy(a, cohort_id).status_code == 201
    assert _buy(b, cohort_id).json()["code"] == "sold_out"


def test_expired_hold_releases_the_seat_and_late_payment_still_works(
    app_settings: Settings,
) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=1))
    a, b = _student(app_settings), _student(app_settings)
    order_id = UUID(_buy(a, cohort_id).json()["id"])

    # The hold passes; the periodic task expires the order and frees the seat.
    _db(
        lambda s: s.execute(
            update(Order)
            .where(Order.id == order_id)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    )
    assert _db(lambda s: service.expire_stale_orders(s)) >= 1
    assert _db(lambda s: s.scalar(select(Order.status).where(Order.id == order_id))) == "expired"

    # Money that arrives late re-takes the free seat and enrolls the student...
    assert _db(lambda s: service.mark_paid(s, order_id, provider_ref=None)) is True
    # ...so the next buyer finds the cohort full.
    assert _buy(b, cohort_id).json()["code"] == "sold_out"


def test_unpaid_hold_never_outlives_booking() -> None:
    now = datetime(2027, 1, 24, 12, 0, tzinfo=UTC)
    two_days = 48 * 60
    hold = lambda closes: service.hold_until(now, two_days, closes)  # noqa: E731
    # Far from the first lecture: the provider's full hold.
    assert hold(None) == hold(now + timedelta(days=9)) == now + timedelta(days=2)
    # Booking closes in 5 hours: the hold ends then.
    assert hold(now + timedelta(hours=5)) == now + timedelta(hours=5)
    # Booked 5 minutes before closing: still 30 minutes to pay.
    assert hold(now + timedelta(minutes=5)) == now + timedelta(minutes=30)


def test_booking_closed_is_refused_but_an_earlier_order_can_still_be_confirmed(
    app_settings: Settings,
) -> None:
    _, cohort_id = asyncio.run(
        _make_cohort(first_lecture_at=datetime.now(UTC) + timedelta(hours=3))
    )
    early, late = _student(app_settings), _student(app_settings)
    order_id = UUID(_buy(early, cohort_id).json()["id"])

    # The first lecture is now 30 minutes away and the early order's hold has expired.
    async def move(s: Any) -> None:
        await s.execute(
            update(CohortSession)
            .where(CohortSession.cohort_id == cohort_id, CohortSession.position == 1)
            .values(starts_at=datetime.now(UTC) + timedelta(minutes=30))
        )
        await s.execute(
            update(Order).where(Order.id == order_id).values(expires_at=datetime.now(UTC))
        )

    _db(move)
    _db(lambda s: service.expire_stale_orders(s))

    # New bookings are refused with their own code; money already sent still counts.
    refused = _buy(late, cohort_id)
    assert (refused.status_code, refused.json()["code"]) == (409, "booking_closed")
    assert _db(lambda s: service.mark_paid(s, order_id, provider_ref=None)) is True


def test_orders_of_other_students_are_invisible(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    a, b = _student(app_settings), _student(app_settings)
    order_id = _buy(a, cohort_id).json()["id"]
    assert b.get(f"/orders/{order_id}").status_code == 404


def test_free_coupon_enrolls_immediately(student: TestClient) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    code = f"FREE{uuid4().hex[:6]}"

    async def add_coupon(s: Any) -> None:
        s.add(Coupon(tenant_id=DEFAULT_TENANT_ID, code=code, kind="percent", value=100))

    _db(add_coupon)
    order = _buy(student, cohort_id, coupon_code=code).json()
    assert order["status"] == "paid" and order["amount_minor"] == 0


def test_periodic_task_runs_on_one_worker_at_a_time() -> None:
    asyncio.run(_ensure_default_tenant())
    calls: list[int] = []

    async def slow_task(session: Any) -> int:
        calls.append(1)
        await asyncio.sleep(0.3)
        return 1

    async def race() -> list[int]:
        engine = create_async_engine(TEST_DATABASE_URL)
        maker = async_sessionmaker(engine)
        task = PeriodicTask(f"test.lock.{uuid4().hex}", 0, slow_task, per_tenant=False)
        runners = [PeriodicRunner([task], DEFAULT_TENANT_ID) for _ in range(3)]
        results = await asyncio.gather(*(r.run_due(maker) for r in runners))
        await engine.dispose()
        return list(results)

    # Three workers try at once; the advisory lock lets exactly one run it.
    assert sorted(asyncio.run(race())) == [0, 0, 1]
    assert len(calls) == 1


def _add_limited_coupon(max_uses: int) -> str:
    """Create a 20% coupon that may be used ``max_uses`` times; return its code."""
    code = f"LIMIT{uuid4().hex[:6]}"

    async def add(s: Any) -> None:
        s.add(
            Coupon(
                tenant_id=DEFAULT_TENANT_ID, code=code, kind="percent", value=20, max_uses=max_uses
            )
        )

    _db(add)
    return code


def test_unpaid_orders_count_toward_coupon_max_uses(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=5))
    code = _add_limited_coupon(max_uses=1)
    a, b = _student(app_settings), _student(app_settings)
    # A's unpaid order holds the only use, so B can't book with it too (#122).
    assert _buy(a, cohort_id, coupon_code=code).json()["discount_minor"] == 100000
    assert _buy(b, cohort_id, coupon_code=code).json()["reason"] == "used_up"


def test_late_payment_on_a_used_up_coupon_still_enrolls(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=5))
    code = _add_limited_coupon(max_uses=1)
    a, b = _student(app_settings), _student(app_settings)
    late_id = UUID(_buy(a, cohort_id, coupon_code=code).json()["id"])

    # A's hold expires, which frees the coupon; B books with it and pays.
    _db(
        lambda s: s.execute(
            update(Order)
            .where(Order.id == late_id)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    )
    _db(lambda s: service.expire_stale_orders(s))
    paid_id = UUID(_buy(b, cohort_id, coupon_code=code).json()["id"])
    assert _db(lambda s: service.mark_paid(s, paid_id, provider_ref=None)) is True

    # A's money arrives late: A still gets the seat, and the count stays at the limit.
    assert _db(lambda s: service.mark_paid(s, late_id, provider_ref=None)) is True
    assert _db(lambda s: s.scalar(select(Coupon.used_count).where(Coupon.code == code))) == 1


def test_order_metrics_show_payments_waiting_for_review(student: TestClient) -> None:
    def pending() -> float:
        labels = {"status": "pending", "provider": "instapay"}
        return REGISTRY.get_sample_value("billing_orders", labels) or 0.0

    def awaiting() -> float:
        return REGISTRY.get_sample_value("billing_orders_awaiting_review") or 0.0

    _db(sample_order_metrics)
    before = pending(), awaiting()
    _, cohort_id = asyncio.run(_make_cohort())
    order_id = _buy(student, cohort_id).json()["id"]
    # A new order is pending, but there is nothing for an admin to check yet.
    _db(sample_order_metrics)
    assert (pending(), awaiting()) == (before[0] + 1, before[1])
    # The transfer reference puts it in the admin's queue.
    student.post(f"/orders/{order_id}/payment-reference", json={"reference": "IPN-1"})
    _db(sample_order_metrics)
    assert (pending(), awaiting()) == (before[0] + 1, before[1] + 1)
