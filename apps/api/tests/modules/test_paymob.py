"""Paymob: the hosted payment page (#101). Paymob itself is simulated."""

import asyncio
import json
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import select, update

from edurima.adapters.paymob import PaymobProvider
from edurima.core.config import Settings
from edurima.modules.billing.models import Order
from edurima.modules.billing.ports import CheckoutRequest, PaymentProviderError
from edurima.modules.billing.providers import registry
from tests.conftest import requires_db
from tests.modules.test_billing import _buy, _db, _student
from tests.modules.test_catalog_and_seats import _make_cohort

PAYMOB = {
    "paymob_secret_key": SecretStr("sk_test_dummy"),
    "paymob_public_key": "pk_test_dummy",
    "paymob_integration_ids": [101, 202],
}


class FakePaymob:
    """Answers the Intention API and remembers what it was asked."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.status = 201

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 201:
            return httpx.Response(self.status, json={"detail": "no"})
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
