"""Paymob: the hosted payment page (#101), the webhook (#102) and lost
webhooks (#103). Paymob itself is simulated."""

import asyncio
import hashlib
import hmac
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from edurima.adapters.paymob import PaymobProvider, read_transaction
from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.core.queue.postgres import run_job
from edurima.main import create_app
from edurima.modules.billing.models import Order
from edurima.modules.billing.ports import CheckoutRequest, PaymentProviderError
from edurima.modules.billing.providers import registry
from edurima.modules.billing.reconciliation import CHECK_JOB, check_payment, queue_checks
from edurima.modules.billing.settlement import SETTLE_JOB
from edurima.modules.cohorts.models import Cohort
from edurima.modules.learning.models import Enrollment
from edurima.worker import bootstrap
from tests.conftest import TEST_DATABASE_URL, requires_db
from tests.modules.test_billing import _buy, _db, _student
from tests.modules.test_catalog_and_seats import _make_cohort

PAYMOB = {
    "paymob_secret_key": SecretStr("sk_test_dummy"),
    "paymob_public_key": "pk_test_dummy",
    "paymob_api_key": SecretStr("api_dummy"),
    "paymob_hmac_secret": SecretStr("hmac_dummy"),
    "paymob_integration_ids": [101, 202],
}


class FakePaymob:
    """Answers the Intention API and remembers what it was asked."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.status = 201
        # What an inquiry finds, by Paymob order id.
        self.transactions: dict[str, dict[str, Any]] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 201:
            return httpx.Response(self.status, json={"detail": "no"})
        path = request.url.path
        if path == "/api/auth/tokens":
            assert json.loads(request.content) == {"api_key": "api_dummy"}
            return httpx.Response(201, json={"token": "tok"})
        if path == "/api/ecommerce/orders/transaction_inquiry":
            asked = json.loads(request.content)
            assert asked["auth_token"] == "tok"
            found = self.transactions.get(asked["order_id"])
            return httpx.Response(200, json=found) if found else httpx.Response(404)
        number = 217_000_000 + uuid4().int % 1_000_000
        return httpx.Response(
            201, json={"intention_order_id": number, "client_secret": f"cs_{number}", "id": "pi_1"}
        )

    @property
    def body(self) -> dict[str, Any]:
        """The last request body."""
        data: dict[str, Any] = json.loads(self.requests[-1].content)
        return data


def _provider(fake: Any) -> PaymobProvider:
    return PaymobProvider(
        secret_key=SecretStr("sk_test_dummy"),
        api_key=SecretStr("api_dummy"),
        public_key="pk_test_dummy",
        integration_ids=[101, 202],
        notification_url="https://api.example.com/webhooks/paymob",
        hold_minutes=15,
        transport=httpx.MockTransport(fake),
    )


def _request(**changes: Any) -> CheckoutRequest:
    values: dict[str, Any] = {
        "order_id": uuid4(),
        "amount_minor": 450050,
        "currency": "EGP",
        "customer_email": "mona@example.com",
        "customer_name": "Mona Adel Samir",
        "description": "Kubernetes in depth",
        "return_url": "https://www.example.com/ar/orders/1",
    }
    return CheckoutRequest(**{**values, **changes})


# --- The adapter (no database) -------------------------------------------------------------
async def test_intention_carries_the_order() -> None:
    fake = FakePaymob()
    request = _request()
    result = await _provider(fake).create_checkout(request)

    sent = fake.requests[0]
    assert str(sent.url) == "https://accept.paymob.com/v1/intention/"
    assert sent.headers["Authorization"] == "Token sk_test_dummy"
    body = fake.body
    # Piasters, and one item that adds up to the total.
    assert body["amount"] == 450050 and body["currency"] == "EGP"
    assert sum(i["amount"] * i["quantity"] for i in body["items"]) == 450050
    assert body["payment_methods"] == [101, 202]
    assert body["special_reference"].startswith(f"{request.order_id}_")
    assert body["notification_url"] == "https://api.example.com/webhooks/paymob"
    assert body["redirection_url"] == "https://www.example.com/ar/orders/1"
    # Paymob insists on every billing field; a missing phone is said to be unknown.
    assert body["billing_data"] == {
        "first_name": "Mona",
        "last_name": "Adel Samir",
        "email": "mona@example.com",
        "phone_number": "NA",
    }

    url = urlsplit(result.redirect_url or "")
    assert url.hostname == "eg.checkout.paymob.com"
    query = parse_qs(url.query)
    assert query["publicKey"] == ["pk_test_dummy"]
    assert query["clientSecret"] == [f"cs_{result.provider_ref}"]


async def test_adapter_errors_hide_personal_data() -> None:
    fake = FakePaymob()
    fake.status = 400
    with pytest.raises(PaymentProviderError, match="^HTTP 400$"):
        await _provider(fake).create_checkout(_request())

    def down(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("mona@example.com")

    def nonsense(_: httpx.Request) -> httpx.Response:
        return httpx.Response(201, json={"client_secret": ""})

    for handler, message in ((down, "ConnectTimeout"), (nonsense, "KeyError")):
        with pytest.raises(PaymentProviderError, match=f"^{message}$"):
            await _provider(handler).create_checkout(_request())


def test_production_refuses_test_keys() -> None:
    """Test cards must never buy real courses."""
    values: dict[str, Any] = {
        "edurima_env": "prod",
        "redis_url": "redis://x",
        "jwt_secret": "x" * 40,
        "mfa_encryption_key": "y" * 43,
        "jitsi_app_secret": "z" * 40,
        "jitsi_webhook_secret": "w" * 40,
        "antivirus_backend": "clamd",
        "s3_secret_access_key": "v" * 40,
        "cors_origins": ["https://www.example.com"],
        "google_redirect_uri": "https://api.example.com/auth/google/callback",
        **PAYMOB,
    }
    with pytest.raises(ValidationError, match="PAYMOB_SECRET_KEY"):
        Settings(**values)
    values["paymob_secret_key"] = "sk_live_dummy"
    with pytest.raises(ValidationError, match="PAYMOB_NOTIFICATION_URL"):
        Settings(**values)
    Settings(**{**values, "paymob_notification_url": "https://api.example.com/webhooks/paymob"})


# --- Checkout and the pay endpoint -----------------------------------------------------------
@pytest.fixture
def paymob(monkeypatch: pytest.MonkeyPatch) -> FakePaymob:
    """Send every Paymob call of the app to the simulation."""
    fake = FakePaymob()
    original = PaymobProvider

    def build(**kwargs: Any) -> PaymobProvider:
        return original(**kwargs, transport=httpx.MockTransport(fake))

    monkeypatch.setattr(registry, "PaymobProvider", build)
    return fake


@pytest.fixture
def app_settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None, **PAYMOB}
    )


@pytest.fixture
def student(app_settings: Settings) -> Iterator[TestClient]:
    client = _student(app_settings)
    yield client
    client.__exit__(None, None, None)


async def _cohort() -> UUID:
    return (await _make_cohort(seats=5))[1]


@requires_db
def test_pay_opens_one_page_per_order(student: TestClient, paymob: FakePaymob) -> None:
    cohort_id = asyncio.run(_cohort())
    r = _buy(student, cohort_id, provider="paymob")
    assert r.status_code == 201
    order = r.json()
    # Checkout only holds the seat: Paymob is not called while seats are locked.
    assert order["provider"] == "paymob" and order["payment"] is None
    assert paymob.requests == []

    first = student.post(f"/orders/{order['id']}/pay", json={"locale": "en"})
    assert first.status_code == 200
    assert paymob.body["amount"] == order["amount_minor"] == 500000
    assert paymob.body["redirection_url"].endswith(f"/en/orders/{order['id']}")
    # Again: the same page, no second payment.
    assert student.post(f"/orders/{order['id']}/pay", json={"locale": "en"}).json() == first.json()
    assert len(paymob.requests) == 1

    saved = _db(lambda s: s.scalar(select(Order).where(Order.id == UUID(order["id"]))))
    assert saved.checkout_url == first.json()["redirect_url"]
    assert saved.provider_ref and saved.status == "pending"


@requires_db
def test_pay_when_paymob_is_down_can_be_retried(student: TestClient, paymob: FakePaymob) -> None:
    order = _buy(student, asyncio.run(_cohort()), provider="paymob").json()
    paymob.status = 500
    r = student.post(f"/orders/{order['id']}/pay", json={"locale": "en"})
    assert r.status_code == 503 and r.json()["code"] == "payment_unavailable"
    # The order and its seat are still there.
    assert student.get(f"/orders/{order['id']}").json()["status"] == "pending"
    paymob.status = 201
    assert student.post(f"/orders/{order['id']}/pay", json={"locale": "en"}).status_code == 200


@requires_db
def test_cancel_only_before_the_payment_page_opens(student: TestClient, paymob: FakePaymob) -> None:
    cohort_id = asyncio.run(_cohort())
    order = _buy(student, cohort_id, provider="paymob").json()
    # Paymob is down: the student cancels and pays by InstaPay.
    paymob.status = 500
    student.post(f"/orders/{order['id']}/pay", json={"locale": "en"})
    assert student.post(f"/orders/{order['id']}/cancel").status_code == 200
    assert student.post(f"/orders/{order['id']}/pay", json={"locale": "en"}).status_code == 409
    transfer = _buy(student, cohort_id).json()
    assert transfer["provider"] == "instapay" and transfer["status"] == "pending"

    # Once the page is open, a card payment may be running.
    paymob.status = 201
    order = _buy(student, asyncio.run(_cohort()), provider="paymob").json()
    assert student.post(f"/orders/{order['id']}/pay", json={"locale": "en"}).status_code == 200
    r = student.post(f"/orders/{order['id']}/cancel")
    assert (r.status_code, r.json()["code"]) == (409, "payment_started")


@requires_db
def test_pay_refusals(student: TestClient, app_settings: Settings, paymob: FakePaymob) -> None:
    cohort_id = asyncio.run(_cohort())
    order = _buy(student, cohort_id, provider="paymob").json()
    # Someone else's order looks like it doesn't exist.
    other = _student(app_settings)
    assert other.post(f"/orders/{order['id']}/pay", json={"locale": "en"}).status_code == 404
    # An InstaPay order has no payment page.
    transfer = _buy(other, cohort_id).json()
    r = other.post(f"/orders/{transfer['id']}/pay", json={"locale": "en"})
    assert r.status_code == 400 and r.json()["reason"] == "not_hosted"
    other.__exit__(None, None, None)

    # Too late: the hold is over, even if the page was opened before.
    assert student.post(f"/orders/{order['id']}/pay", json={"locale": "en"}).status_code == 200
    _db(
        lambda s: s.execute(
            update(Order).where(Order.id == UUID(order["id"])).values(expires_at=Order.created_at)
        )
    )
    assert student.post(f"/orders/{order['id']}/pay", json={"locale": "en"}).status_code == 409


@requires_db
def test_paymob_is_refused_until_configured(settings: Settings) -> None:
    plain = settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None}
    )
    client = _student(plain)
    r = _buy(client, asyncio.run(_cohort()), provider="paymob")
    assert r.status_code == 400 and r.json()["reason"] == "unknown_provider"
    client.__exit__(None, None, None)


# --- The webhook (#102) ------------------------------------------------------------------------
def _transaction(order: Order, /, **changes: Any) -> dict[str, Any]:
    """A transaction as Paymob posts it, for one of our orders."""
    return {
        "id": uuid4().int % 10**9,
        "pending": False,
        "amount_cents": order.amount_minor,
        "success": True,
        "is_auth": False,
        "is_capture": False,
        "is_standalone_payment": True,
        "is_voided": False,
        "is_refunded": False,
        "is_3d_secure": True,
        "integration_id": 101,
        "has_parent_transaction": False,
        "order": {"id": int(order.provider_ref or 0), "merchant_order_id": f"{order.id}_ab"},
        "created_at": "2026-12-24T11:33:44.592345",
        "currency": "EGP",
        "source_data": {"pan": "2346", "type": "card", "sub_type": "MasterCard"},
        "error_occured": False,
        "owner": 302852,
        **changes,
    }


def _sign(t: dict[str, Any]) -> str:
    """The signature, written out by hand so the test doesn't repeat the code's list."""
    source = t["source_data"]

    def flag(name: str) -> str:
        return "true" if t[name] else "false"

    text = (
        f"{t['amount_cents']}{t['created_at']}{t['currency']}{flag('error_occured')}"
        f"{flag('has_parent_transaction')}{t['id']}{t['integration_id']}{flag('is_3d_secure')}"
        f"{flag('is_auth')}{flag('is_capture')}{flag('is_refunded')}"
        f"{flag('is_standalone_payment')}{flag('is_voided')}{t['order']['id']}{t['owner']}"
        f"{flag('pending')}{source['pan']}{source['sub_type']}{source['type']}{flag('success')}"
    )
    return hmac.new(b"hmac_dummy", text.encode(), hashlib.sha512).hexdigest()


def _post(client: TestClient, t: dict[str, Any], signature: str | None = None) -> httpx.Response:
    return client.post(
        "/webhooks/paymob",
        params={"hmac": _sign(t) if signature is None else signature},
        json={"type": "TRANSACTION", "obj": t},
    )


def _work() -> None:
    """Run the queued payment results like the worker does, and no other test's jobs."""

    async def run() -> None:
        engine = create_async_engine(TEST_DATABASE_URL)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        bootstrap()
        try:
            async with factory() as session:
                jobs = await session.scalars(
                    select(Job).where(Job.kind == SETTLE_JOB, Job.status == "queued")
                )
            for job in jobs:
                assert await run_job(factory, job) == "done"
        finally:
            await engine.dispose()

    asyncio.run(run())


def _order(client: TestClient, cohort_id: UUID) -> Order:
    """An order whose payment page was opened."""
    order_id = _buy(client, cohort_id, provider="paymob").json()["id"]
    assert client.post(f"/orders/{order_id}/pay", json={"locale": "en"}).status_code == 200
    return _saved(UUID(order_id))


def _saved(order_id: UUID) -> Order:
    order: Order = _db(lambda s: s.scalar(select(Order).where(Order.id == order_id)))
    return order


def _enrollments(order_id: UUID) -> int:
    count: int = _db(
        lambda s: s.scalar(select(func.count()).where(Enrollment.order_id == order_id))
    )
    return count


def _count(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_transaction_outcomes() -> None:
    order = Order(id=uuid4(), amount_minor=5, provider_ref="7")

    def outcome(**changes: Any) -> str | None:
        result = read_transaction(_transaction(order, **changes), [101])
        return result.outcome if result else None

    assert outcome() == "paid"
    assert outcome(success=False) == "declined"
    # Not final, or money only reserved.
    assert outcome(pending=True) is None
    assert outcome(is_auth=True) is None
    # A successful refund is never a payment; a failed refund is no news.
    assert outcome(is_refunded=True) == "reversed"
    assert outcome(is_voided=True) == "reversed"
    assert outcome(has_parent_transaction=True) == "reversed"
    assert outcome(has_parent_transaction=True, success=False) is None
    # Another integration (a test one), or nonsense.
    assert outcome(integration_id=999) is None
    assert outcome(order=None) is None
    assert outcome(order={"id": "x"}) is None


@requires_db
def test_webhook_enrolls_once(student: TestClient, paymob: FakePaymob) -> None:
    order = _order(student, asyncio.run(_cohort()))
    t = _transaction(order)
    # Sent three times, before and after the worker ran.
    assert _post(student, t).json() == {"status": "accepted"}
    assert _post(student, t).status_code == 200
    _work()
    assert _post(student, t).status_code == 200
    _work()

    paid = _saved(order.id)
    assert paid.status == "paid" and paid.provider_payment_id == str(t["id"])
    assert _enrollments(order.id) == 1


@requires_db
def test_forged_webhooks_are_refused_and_counted(student: TestClient, paymob: FakePaymob) -> None:
    order = _order(student, asyncio.run(_cohort()))
    before = _count("webhook_rejected_total", source="paymob")
    t = _transaction(order, success=False)
    genuine = _sign(t)
    # A declined payment turned into a paid one, no signature, and garbage.
    assert _post(student, {**t, "success": True}, genuine).status_code == 401
    assert _post(student, t, "").status_code == 401
    assert _post(student, t, "é" * 128).status_code == 401
    assert _count("webhook_rejected_total", source="paymob") == before + 3
    _work()
    assert _saved(order.id).status == "pending"


@requires_db
def test_own_receipt_cannot_pay_another_order(student: TestClient, paymob: FakePaymob) -> None:
    """Our order id isn't signed: changing it must not move a payment to another order."""
    first = _order(student, asyncio.run(_cohort()))
    second = _order(student, asyncio.run(_cohort()))
    t = _transaction(first)
    signature = _sign(t)
    t["order"] = {**t["order"], "merchant_order_id": f"{second.id}_ab"}
    assert _post(student, t, signature).status_code == 200
    _work()
    assert _saved(second.id).status == "pending"
    assert _saved(first.id).status == "paid"


@requires_db
def test_declined_card_keeps_the_order_open(student: TestClient, paymob: FakePaymob) -> None:
    order = _order(student, asyncio.run(_cohort()))
    _post(student, _transaction(order, success=False))
    _work()
    assert _saved(order.id).status == "pending"
    # The next attempt works.
    _post(student, _transaction(order))
    _work()
    assert _saved(order.id).status == "paid"


@requires_db
def test_payments_that_need_a_person(student: TestClient, paymob: FakePaymob) -> None:
    def problems(reason: str) -> float:
        return _count("billing_payment_problems_total", reason=reason)

    def expect(reason: str, t: dict[str, Any]) -> None:
        before = problems(reason)
        assert _post(student, t).status_code == 200
        _work()
        assert problems(reason) == before + 1, reason

    cohort_id = asyncio.run(_cohort())
    order = _order(student, cohort_id)
    cheap = _transaction(order, amount_cents=100)
    expect("wrong_amount", cheap)
    assert _saved(order.id).status == "pending"

    # Paid after the hold ended, and the group filled up meanwhile.
    def fill(session: Any) -> Any:
        return session.execute(
            update(Cohort).where(Cohort.id == cohort_id).values(seats_taken=5, status="full")
        )

    def expire(session: Any) -> Any:
        return session.execute(update(Order).where(Order.id == order.id).values(status="expired"))

    _db(expire)
    _db(fill)
    late = _transaction(order)
    expect("not_deliverable", late)
    stuck = _saved(order.id)
    assert stuck.status == "expired" and _enrollments(order.id) == 0
    assert stuck.provider_payment_id == str(late["id"])
    # Refunding it is the expected answer, not another problem.
    before = problems("reversed")
    _post(student, {**late, "is_refunded": True})
    _work()
    assert problems("reversed") == before

    # Paid twice, then refunded in the dashboard.
    other = _order(student, asyncio.run(_cohort()))
    paid = _transaction(other)
    _post(student, paid)
    _work()
    expect("paid_twice", _transaction(other))
    expect("reversed", {**paid, "is_refunded": True})
    assert _saved(other.id).status == "paid"

    unknown = _transaction(other)
    unknown["order"] = {"id": 1}
    expect("unknown_order", unknown)


@requires_db
def test_webhook_ignores_other_news(student: TestClient, paymob: FakePaymob) -> None:
    r = student.post("/webhooks/paymob", json={"type": "TOKEN", "obj": {}})
    assert r.json() == {"status": "ignored"}


@requires_db
def test_webhook_is_hidden_until_configured(settings: Settings) -> None:
    with TestClient(create_app(settings.model_copy(update={"redis_url": None}))) as client:
        assert client.post("/webhooks/paymob", json={"type": "TOKEN", "obj": {}}).status_code == 404


# --- Lost webhooks (#103) ----------------------------------------------------------------------
def _age(order_id: UUID, minutes: int, **values: Any) -> None:
    """Pretend the order was made ``minutes`` ago."""
    created = datetime.now(UTC) - timedelta(minutes=minutes)
    _db(
        lambda s: s.execute(
            update(Order).where(Order.id == order_id).values(created_at=created, **values)
        )
    )


def _queue_checks(order: Order) -> int:
    """Run the periodic task; how many questions were queued about this order."""

    async def run(session: Any) -> int:
        await queue_checks(session, limit=1000)
        count: int = await session.scalar(
            select(func.count()).where(
                Job.kind == CHECK_JOB,
                Job.status == "queued",
                Job.payload["provider_ref"].astext == order.provider_ref,
            )
        )
        return count

    queued: int = _db(run)
    return queued


def _check(order: Order, app_settings: Settings) -> bool:
    changed: bool = _db(
        lambda s: check_payment(
            s, app_settings, provider_name="paymob", provider_ref=order.provider_ref or ""
        )
    )
    return changed


@requires_db
def test_a_lost_webhook_is_settled(
    student: TestClient, paymob: FakePaymob, app_settings: Settings
) -> None:
    order = _order(student, asyncio.run(_cohort()))
    reference = order.provider_ref or ""
    # Nobody paid yet.
    assert _check(order, app_settings) is False
    # Paid; the webhook never came and the hold ended.
    _age(order.id, 16, status="expired")
    paymob.transactions[reference] = _transaction(order)
    assert _queue_checks(order) == 1
    assert _check(order, app_settings) is True
    assert _saved(order.id).status == "paid" and _enrollments(order.id) == 1
    # The webhook arrives after all: nothing changes.
    _post(student, paymob.transactions[reference])
    _work()
    assert _enrollments(order.id) == 1
    # A paid order is never asked about again.
    _age(order.id, 40, provider_checked_at=None)
    assert _queue_checks(order) == 1  # still only the first question


@requires_db
def test_questions_are_spaced_out(student: TestClient, paymob: FakePaymob) -> None:
    order = _order(student, asyncio.run(_cohort()))

    def asked(minutes: int, checked_minutes_ago: int | None) -> bool:
        checked = (
            None
            if checked_minutes_ago is None
            else datetime.now(UTC) - timedelta(minutes=checked_minutes_ago)
        )
        _age(order.id, minutes, provider_checked_at=checked)
        before = _db(lambda s: s.scalar(select(func.count()).where(Job.kind == CHECK_JOB)) or 0)
        _queue_checks(order)
        after = _db(lambda s: s.scalar(select(func.count()).where(Job.kind == CHECK_JOB)) or 0)
        return bool(after > before)

    # Leave room for the webhook first.
    assert not asked(10, None)
    assert asked(16, None)
    # Fresh: every 10 minutes. Paid just after a question, it is settled well within 30.
    assert not asked(20, 5)
    assert asked(27, 11)
    # Older: every two hours, for two days.
    assert not asked(300, 60)
    assert asked(300, 125)
    assert not asked(3000, None)


async def test_inquiry_errors_are_retried() -> None:
    def refused(_: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    with pytest.raises(PaymentProviderError, match="^HTTP 403$"):
        await _provider(refused).find_payment("7")

    # An answer about another order is never applied.
    fake = FakePaymob()
    fake.transactions["7"] = _transaction(Order(id=uuid4(), amount_minor=5, provider_ref="8"))
    with pytest.raises(PaymentProviderError, match="^another order$"):
        await _provider(fake).find_payment("7")
