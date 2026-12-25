"""One reminder before an unpaid order expires (#445)."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.modules.billing import reminders, service
from edurima.modules.billing.models import Order
from tests.conftest import requires_db
from tests.modules.test_billing import _buy, _db, _student, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db
BEFORE = timedelta(hours=12)


@pytest.fixture
def order(app_settings: Settings) -> Iterator[tuple[TestClient, UUID]]:  # noqa: F811
    """A new order that nobody has paid, and its buyer."""
    client = _student(app_settings)
    _, cohort_id = asyncio.run(_make_cohort())
    yield client, UUID(_buy(client, cohort_id).json()["id"])


def _set(order_id: UUID, **values: Any) -> None:
    """Change the order's row, for example its dates."""
    _db(lambda s: s.execute(update(Order).where(Order.id == order_id).values(**values)))


def _near_end(order_id: UUID) -> None:
    """Booked 40 hours ago with a hold of 48."""
    now = datetime.now(UTC)
    _set(order_id, created_at=now - timedelta(hours=40), expires_at=now + timedelta(hours=8))


def _run() -> None:
    """The periodic task; other tests' orders may be handled too."""
    _db(lambda s: reminders.remind_unpaid(s, BEFORE, limit=1000))


def _sent(order_id: UUID) -> list[dict[str, Any]]:
    """The reminders queued for this order."""
    query = select(Job.payload).where(
        Job.kind == "notifications.send_payment_reminder",
        Job.payload["order_id"].astext == str(order_id),
    )
    return list(_db(lambda s: s.scalars(query)))


def test_one_reminder_near_the_end(order: tuple[TestClient, UUID]) -> None:
    _, order_id = order
    # Two days are left: too early.
    _run()
    assert _sent(order_id) == []

    # Near the end one email is queued, also when the task runs again.
    _near_end(order_id)
    _run()
    _run()
    [mail] = _sent(order_id)
    assert mail["email"] and mail["course_title"] and mail["amount_minor"] > 0
    assert mail["order_number"] == service.order_number(order_id)


def test_two_workers_send_one(order: tuple[TestClient, UUID]) -> None:
    """The lock and the stamp hold when the task runs twice at the same moment."""
    from concurrent.futures import ThreadPoolExecutor

    _, order_id = order
    _near_end(order_id)
    with ThreadPoolExecutor(2) as pool:
        for done in [pool.submit(_run), pool.submit(_run)]:
            done.result()
    assert len(_sent(order_id)) == 1


@pytest.mark.parametrize(
    "values",
    [
        {"status": "expired"},
        {"status": "failed"},
        {"expires_at": datetime(2026, 1, 1, tzinfo=UTC)},
        # The payer did their part; we have to look at it.
        {"customer_reference": "IPN-1"},
        {"proof_key": "proofs/x.png"},
        # Booked an hour ago with a hold of nine: too short for a reminder.
        {"created_at": datetime.now(UTC) - timedelta(hours=1)},
    ],
    ids=["expired", "failed", "past", "reference", "screenshot", "short"],
)
def test_no_reminder(order: tuple[TestClient, UUID], values: dict[str, Any]) -> None:
    _, order_id = order
    _near_end(order_id)
    _set(order_id, **values)
    _run()
    assert _sent(order_id) == []


def test_no_reminder_after_payment(order: tuple[TestClient, UUID]) -> None:
    _, order_id = order
    _near_end(order_id)
    assert _db(lambda s: service.mark_paid(s, order_id, provider_ref=None)) is True
    _run()
    assert _sent(order_id) == []
