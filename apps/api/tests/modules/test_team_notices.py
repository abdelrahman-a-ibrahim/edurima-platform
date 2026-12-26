"""What the team hears by email (#464): a payment to confirm, and the morning summary."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete, select, update

from edurima.core.config import Settings, get_settings
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.modules.billing.models import Order
from edurima.modules.billing.service import order_number
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.reports import team
from tests.conftest import requires_db
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_payment_proofs import Shop

pytestmark = requires_db

REFERENCE = "IPN-998877"


@pytest.fixture
def shop(app_settings: Settings) -> Iterator[Shop]:  # noqa: F811
    """A student with an unpaid order."""
    shop = Shop(app_settings)
    yield shop
    shop.student.__exit__(None, None, None)


def _queued(order_id: str) -> list[dict[str, Any]]:
    """Emails to the team about this order."""
    query = select(Job.payload).where(
        Job.kind == "notifications.send_payment_waiting",
        Job.payload["order_number"].astext == order_number(UUID(order_id)),
    )
    return list(_db(lambda s: s.scalars(query)))


def _refer(shop: Shop, reference: str = REFERENCE) -> None:
    """The student sends the transfer reference."""
    r = shop.student.post(
        f"/orders/{shop.order_id}/payment-reference", json={"reference": reference}
    )
    assert r.status_code == 200, r.text


@pytest.fixture
def inbox(monkeypatch: pytest.MonkeyPatch) -> MemoryMailer:
    """The team's inbox; the emails are in English."""
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    settings = get_settings().model_copy(
        update={"team_email": "team@edurima.example", "team_locale": "en"}
    )
    monkeypatch.setattr(handlers, "get_settings", lambda: settings)
    monkeypatch.setattr(team, "get_settings", lambda: settings)
    return mailer


def test_one_email_per_order_without_the_student(shop: Shop, inbox: MemoryMailer) -> None:
    assert _queued(shop.order_id) == []
    # A reference, another one, then a screenshot: one payment, one email.
    _refer(shop)
    _refer(shop, "IPN-2")
    shop.scan(shop.upload())
    [mail] = _queued(shop.order_id)

    ctx: JobContext = None  # type: ignore[assignment]
    asyncio.run(handlers.send_payment_waiting(ctx, mail))
    [message] = inbox.sent
    assert message.to == "team@edurima.example"
    assert "EGP 5,000" in message.text and "/en/admin/orders" in message.text
    # Nothing about the person or the transfer leaves the admin panel.
    me = shop.student.get("/me").json()
    for secret in (REFERENCE, "IPN-2", me["email"], me["full_name"], shop.order_id):
        assert secret not in message.text + message.html + str(mail)


def test_a_screenshot_counts_once_it_is_clean(shop: Shop) -> None:
    bad = shop.upload(b"not an image")
    shop.scan(bad)
    assert _queued(shop.order_id) == []
    good = shop.upload()
    assert _queued(shop.order_id) == []
    shop.scan(good)
    assert len(_queued(shop.order_id)) == 1


def test_the_morning_email(shop: Shop, inbox: MemoryMailer) -> None:
    def at(hour: int) -> datetime:
        """An hour of a day that no other test uses."""
        return datetime(2031, 3, 4, hour, 30, tzinfo=team.ZONE)

    def digests() -> list[dict[str, Any]]:
        """The queued emails of that day."""
        query = select(Job.payload).where(Job.dedupe_key.like("team-digest:%:2031-03-04"))
        return list(_db(lambda s: s.scalars(query)))

    def counts() -> dict[str, int]:
        """What waits now; other tests leave rows behind, so compare before and after."""
        return dict(_db(team.waiting))

    _db(lambda s: s.execute(delete(Job).where(Job.dedupe_key.like("team-digest:%"))))
    before = counts()
    _refer(shop)
    assert counts()["payments"] == before.get("payments", 0) + 1
    # Its time ran out after the transfer: the money may be here, the place is gone.
    now = datetime.now(UTC)
    order = update(Order).where(Order.id == UUID(shop.order_id))
    _db(lambda s: s.execute(order.values(status="expired", expires_at=now)))
    assert counts().get("payments", 0) == before.get("payments", 0)
    assert counts()["late_payments"] == before.get("late_payments", 0) + 1
    # Not for ever.
    _db(lambda s: s.execute(order.values(expires_at=now - timedelta(days=8))))
    assert counts().get("late_payments", 0) == before.get("late_payments", 0)
    _db(lambda s: s.execute(order.values(status="pending")))

    # Only in the morning, and once.
    for hour in (8, 12, 20):
        assert _db(lambda s, h=hour: team.queue_digest(s, at(h))) == 0
    assert digests() == []
    for _ in range(2):
        _db(lambda s: team.queue_digest(s, at(9)))
    [payload] = digests()
    assert payload["counts"]["payments"] >= 1

    ctx: JobContext = None  # type: ignore[assignment]
    asyncio.run(handlers.send_team_digest(ctx, {"counts": {"payments": 2, "reviews": 1}}))
    [message] = inbox.sent
    assert message.subject == "Waiting for you today: 3"
    assert "Payments to confirm: 2" in message.text and "/en/admin/reviews" in message.text
    assert "Reported" not in message.text


def test_silence(monkeypatch: pytest.MonkeyPatch, inbox: MemoryMailer) -> None:
    morning = datetime(2031, 3, 5, 9, 30, tzinfo=team.ZONE)

    async def nothing(_: Any) -> dict[str, int]:
        return {}

    # Nothing waits: no email.
    monkeypatch.setattr(team, "waiting", nothing)
    assert _db(lambda s: team.queue_digest(s, morning)) == 0
    # No inbox: nothing is queued or sent, and nothing fails.
    settings = get_settings().model_copy(update={"team_email": None})
    monkeypatch.setattr(team, "get_settings", lambda: settings)
    monkeypatch.setattr(handlers, "get_settings", lambda: settings)
    assert _db(lambda s: team.queue_digest(s, morning)) == 0
    ctx: JobContext = None  # type: ignore[assignment]
    asyncio.run(handlers.send_payment_waiting(ctx, {}))
    asyncio.run(handlers.send_team_digest(ctx, {}))
    assert inbox.sent == []
