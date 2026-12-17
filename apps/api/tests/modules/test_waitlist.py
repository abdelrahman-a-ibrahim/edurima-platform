"""Waitlist of a full cohort (#127): queue, held seat offers, expiry, concurrency."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue.models import Job
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.main import create_app
from edurima.modules.billing import service as billing
from edurima.modules.billing.models import Order
from edurima.modules.cohorts import service
from edurima.modules.cohorts.models import Cohort, WaitlistEntry
from tests.conftest import TEST_DATABASE_URL, requires_db
from tests.modules.test_auth import _email, _ensure_default_tenant, _login, _signup_and_verify
from tests.modules.test_billing import _buy, _db
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


class Student:
    """A logged-in student: an API client plus their email address."""

    def __init__(self, app_settings: Settings) -> None:
        asyncio.run(_ensure_default_tenant())
        self.email = _email()
        self.client = TestClient(create_app(app_settings))
        self.client.__enter__()
        _signup_and_verify(self.client, self.email)
        _login(self.client, self.email)
        self.client.headers["X-CSRF-Token"] = self.client.cookies.get("edurima_csrf") or ""

    def join(self, cohort_id: UUID) -> Any:
        """POST to the cohort's waitlist."""
        return self.client.post(f"/cohorts/{cohort_id}/waitlist")

    def place(self, cohort_id: UUID) -> Any:
        """The student's waitlist place (None = not on it)."""
        return self.client.get(f"/cohorts/{cohort_id}/waitlist").json()


@pytest.fixture
def make_student(settings: Settings) -> Iterator[Any]:
    """Factory for logged-in students; their clients are closed after the test."""
    app_settings = settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None}
    )
    made: list[Student] = []

    def make() -> Student:
        made.append(Student(app_settings))
        return made[-1]

    yield make
    for s in made:
        s.client.__exit__(None, None, None)


def _seats_taken(cohort_id: UUID) -> int:
    return _db(lambda s: s.scalar(select(Cohort.seats_taken).where(Cohort.id == cohort_id)))


def _expire_order(order_id: UUID) -> None:
    """Let an order's hold pass and run the billing sweep (which releases its seat)."""
    _db(
        lambda s: s.execute(
            update(Order)
            .where(Order.id == order_id)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    )
    _db(billing.expire_stale_orders)


def _full_cohort(make_student: Any, seats: int = 1) -> tuple[UUID, list[UUID]]:
    """A cohort whose seats are all held by pending orders; returns (cohort, order ids)."""
    _, cohort_id = asyncio.run(_make_cohort(seats=seats))
    orders = [UUID(_buy(make_student().client, cohort_id).json()["id"]) for _ in range(seats)]
    return cohort_id, orders


def test_only_a_full_cohort_has_a_waitlist_and_positions_count_up(make_student: Any) -> None:
    _, open_cohort = asyncio.run(_make_cohort(seats=1))
    b, c = make_student(), make_student()
    # Seats are left: buy instead of queueing.
    assert b.join(open_cohort).json()["code"] == "waitlist_unavailable"

    cohort_id, _ = _full_cohort(make_student)
    first = {"status": "waiting", "position": 1, "offer_expires_at": None}
    assert b.join(cohort_id).json() == first
    assert c.join(cohort_id).json()["position"] == 2
    # Joining twice keeps the same place; not joined = null.
    assert b.join(cohort_id).json()["position"] == 1
    assert make_student().place(cohort_id) is None

    # Leaving moves everyone behind up.
    assert b.client.delete(f"/cohorts/{cohort_id}/waitlist").status_code == 204
    assert c.place(cohort_id)["position"] == 1


def test_a_freed_seat_is_held_for_the_first_in_line(make_student: Any) -> None:
    cohort_id, [order_id] = _full_cohort(make_student)
    b, c, d = make_student(), make_student(), make_student()
    b.join(cohort_id)
    c.join(cohort_id)

    # The pending order expires: the seat stays taken, held for b, who gets an email.
    _expire_order(order_id)
    assert _seats_taken(cohort_id) == 1
    offer = b.place(cohort_id)
    assert offer["status"] == "offered" and offer["offer_expires_at"]
    jobs = _db(
        lambda s: s.scalars(select(Job).where(Job.kind == "notifications.send_waitlist_offer"))
    )
    assert any(j.payload["email"] == b.email for j in jobs)

    # Nobody else can take the held seat; b can, and leaves the waitlist.
    assert _buy(d.client, cohort_id).json()["code"] == "sold_out"
    assert _buy(c.client, cohort_id).json()["code"] == "sold_out"
    assert _buy(b.client, cohort_id).status_code == 201
    assert b.place(cohort_id) is None
    assert _seats_taken(cohort_id) == 1
    assert c.place(cohort_id)["position"] == 1


def test_an_unused_offer_passes_to_the_next_then_back_on_sale(make_student: Any) -> None:
    cohort_id, [order_id] = _full_cohort(make_student)
    b, c, d = make_student(), make_student(), make_student()
    b.join(cohort_id)
    c.join(cohort_id)
    _expire_order(order_id)

    # b's offer runs out: the seat goes to c.
    _db(
        lambda s: s.execute(
            update(WaitlistEntry)
            .where(WaitlistEntry.cohort_id == cohort_id, WaitlistEntry.status == "offered")
            .values(offer_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    )
    assert _db(service.expire_waitlist_offers) >= 1
    assert b.place(cohort_id) is None
    assert c.place(cohort_id)["status"] == "offered"

    # c leaves instead: nobody is waiting, so the seat goes back on sale.
    c.client.delete(f"/cohorts/{cohort_id}/waitlist")
    assert _seats_taken(cohort_id) == 0
    assert _buy(d.client, cohort_id).status_code == 201


def test_paid_students_cannot_join_and_leave_the_queue(make_student: Any) -> None:
    _, cohort_id = asyncio.run(_make_cohort(seats=2))
    a, b = make_student(), make_student()
    a_order = UUID(_buy(a.client, cohort_id).json()["id"])
    b_order = UUID(_buy(b.client, cohort_id).json()["id"])
    # a queued while their own order was still pending (an edge case), then paid.
    a.join(cohort_id)
    assert _db(lambda s: billing.mark_paid(s, a_order, provider_ref=None)) is True
    assert a.place(cohort_id) is None
    assert a.join(cohort_id).json()["code"] == "already_enrolled"
    assert _db(lambda s: billing.mark_paid(s, b_order, provider_ref=None)) is True


def test_raising_the_seat_limit_offers_the_new_seats_to_the_queue(make_student: Any) -> None:
    cohort_id, _ = _full_cohort(make_student)
    b, c, d = make_student(), make_student(), make_student()
    b.join(cohort_id)
    c.join(cohort_id)

    # The admin adds two seats; the sweep offers them before anyone else can buy.
    _db(
        lambda s: s.execute(
            update(Cohort).where(Cohort.id == cohort_id).values(seat_limit=3, status="open")
        )
    )
    assert _db(service.offer_free_seats) == 2
    assert b.place(cohort_id)["status"] == c.place(cohort_id)["status"] == "offered"
    assert _seats_taken(cohort_id) == 3
    assert _buy(d.client, cohort_id).json()["code"] == "sold_out"


async def _in_tx(fn: Any) -> Any:
    """Run ``fn(session)`` in its own connection and transaction (for races)."""
    engine = create_async_engine(TEST_DATABASE_URL)
    token = set_current_tenant(DEFAULT_TENANT_ID)
    try:
        async with async_sessionmaker(engine)() as s, s.begin():
            return await fn(s)
    finally:
        reset_current_tenant(token)
        await engine.dispose()


def test_concurrent_releases_and_buyers_never_overbook(make_student: Any) -> None:
    cohort_id, _ = _full_cohort(make_student, seats=2)
    waiting = [make_student() for _ in range(3)]
    for w in waiting:
        w.join(cohort_id)

    async def race() -> list[Any]:
        # Two seats freed at once while eight strangers try to buy.
        releases = [_in_tx(lambda s: service.release_seat(s, cohort_id)) for _ in range(2)]

        async def stranger(s: Any) -> Any:
            try:
                return await service.reserve_seat(s, cohort_id)
            except service.SoldOutError as exc:
                return exc

        buyers = [_in_tx(stranger) for _ in range(8)]
        return await asyncio.gather(*releases, *buyers)

    results = asyncio.run(race())
    # Strangers get nothing; exactly the first two in line hold the two seats.
    assert all(isinstance(r, service.SoldOutError) for r in results[2:])
    assert [w.place(cohort_id)["status"] for w in waiting] == ["offered", "offered", "waiting"]
    assert _seats_taken(cohort_id) == 2
