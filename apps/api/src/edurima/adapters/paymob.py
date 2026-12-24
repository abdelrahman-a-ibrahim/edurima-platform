"""Paymob (Egypt) payment gateway: cards, Meeza and mobile wallets (#101).

Plain HTTP calls to Paymob's documented Intention API, so no SDK is added. The
student pays on Paymob's own page: card data never reaches our servers.

Test and live use the same addresses. The keys and the integration ids decide
the mode, and they come from configuration.
"""

import hashlib
import hmac
import secrets
from typing import Any, Literal
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

from edurima.modules.billing.ports import (
    CheckoutRequest,
    CheckoutResult,
    PaymentProviderError,
    PaymentResult,
)

# The signed fields of a transaction, in Paymob's order ("a.b" is nested).
_SIGNED_FIELDS = (
    "amount_cents",
    "created_at",
    "currency",
    "error_occured",
    "has_parent_transaction",
    "id",
    "integration_id",
    "is_3d_secure",
    "is_auth",
    "is_capture",
    "is_refunded",
    "is_standalone_payment",
    "is_voided",
    "order.id",
    "owner",
    "pending",
    "source_data.pan",
    "source_data.sub_type",
    "source_data.type",
    "success",
)

# Paymob requires these billing fields even when we don't know them.
_UNKNOWN = "NA"
# Long course titles are cut: the name is only a label on the payment page.
_ITEM_NAME_MAX = 50


class PaymobProvider:
    """Hosted checkout through Paymob's Intention API."""

    name = "paymob"
    # Our integration ids are in Egyptian pounds; USD goes through Paddle (#31).
    currencies = frozenset({"EGP"})
    hosted = True

    def __init__(
        self,
        *,
        secret_key: SecretStr,
        api_key: SecretStr,
        public_key: str,
        integration_ids: list[int],
        notification_url: str,
        hold_minutes: int,
        api_url: str = "https://accept.paymob.com",
        checkout_url: str = "https://eg.checkout.paymob.com/",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Remember the account; ``transport`` replaces the network in tests."""
        self.hold_minutes = hold_minutes
        self._secret_key = secret_key
        self._api_key = api_key
        self._public_key = public_key
        self._integration_ids = integration_ids
        self._notification_url = notification_url
        self._api_url = api_url.rstrip("/")
        self._checkout_url = checkout_url
        self._transport = transport

    async def create_checkout(self, request: CheckoutRequest) -> CheckoutResult:
        """Create a payment intention and return the page where the student pays.

        Raises:
            PaymentProviderError: Paymob is unreachable, refused, or answered nonsense.
        """
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as http:
                response = await http.post(
                    f"{self._api_url}/v1/intention/",
                    headers={"Authorization": f"Token {self._secret_key.get_secret_value()}"},
                    json=self._intention(request),
                )
                response.raise_for_status()
                body = response.json()
            # The Paymob order id comes back in every webhook for this payment.
            reference = str(int(body["intention_order_id"]))
            client_secret = body["client_secret"]
            if not isinstance(client_secret, str) or not client_secret:
                raise ValueError("client_secret")
        except httpx.HTTPStatusError as exc:
            # The status only: the body may repeat the student's details.
            raise PaymentProviderError(f"HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise PaymentProviderError(type(exc).__name__) from exc
        query = urlencode({"publicKey": self._public_key, "clientSecret": client_secret})
        return CheckoutResult(provider_ref=reference, redirect_url=f"{self._checkout_url}?{query}")

    async def find_payment(self, provider_ref: str) -> PaymentResult | None:
        """Ask for the order's transaction (#103); see the port.

        A fresh token each time: checks are rare, and a kept token would expire.
        """
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as http:
                response = await http.post(
                    f"{self._api_url}/api/auth/tokens",
                    json={"api_key": self._api_key.get_secret_value()},
                )
                response.raise_for_status()
                response = await http.post(
                    f"{self._api_url}/api/ecommerce/orders/transaction_inquiry",
                    json={"auth_token": response.json()["token"], "order_id": provider_ref},
                )
                # Nobody tried to pay this order.
                if response.status_code == 404:
                    return None
                response.raise_for_status()
                transaction = response.json()
            if not isinstance(transaction, dict):
                raise TypeError("transaction")
        except httpx.HTTPStatusError as exc:
            raise PaymentProviderError(f"HTTP {exc.response.status_code}") from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise PaymentProviderError(type(exc).__name__) from exc
        result = read_transaction(transaction, self._integration_ids)
        # Never apply an answer about another order.
        if result is not None and result.provider_ref != provider_ref:
            raise PaymentProviderError("another order")
        return result

    def _intention(self, request: CheckoutRequest) -> dict[str, Any]:
        """Map our order to Paymob's request body."""
        first, _, last = request.customer_name.strip().partition(" ")
        return {
            # Paymob counts in piasters, like our minor units.
            "amount": request.amount_minor,
            "currency": request.currency,
            "payment_methods": self._integration_ids,
            # One line whose amount equals the total, as Paymob requires.
            "items": [
                {
                    "name": request.description[:_ITEM_NAME_MAX],
                    "amount": request.amount_minor,
                    "quantity": 1,
                }
            ],
            "billing_data": {
                "first_name": first or _UNKNOWN,
                "last_name": last.strip() or _UNKNOWN,
                "email": request.customer_email,
                "phone_number": request.customer_phone or _UNKNOWN,
            },
            # Shown in Paymob's dashboard, to find our order. The random tail keeps it
            # unique when an attempt is repeated after a network error.
            "special_reference": f"{request.order_id}_{secrets.token_hex(4)}",
            "notification_url": self._notification_url,
            "redirection_url": request.return_url,
        }


# --- The transaction callback (#102) -------------------------------------------------------
def _signed_value(transaction: dict[str, Any], path: str) -> str:
    """One field as Paymob writes it in the signed text."""
    value: Any = transaction
    for key in path.split("."):
        value = value.get(key) if isinstance(value, dict) else None
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def signature_is_valid(secret: SecretStr, transaction: dict[str, Any], received: str) -> bool:
    """Whether Paymob signed this transaction: HMAC-SHA512 over the joined fields."""
    text = "".join(_signed_value(transaction, path) for path in _SIGNED_FIELDS)
    expected = hmac.new(secret.get_secret_value().encode(), text.encode(), hashlib.sha512)
    # Constant time, and as bytes: comparing non-ASCII text would raise.
    return hmac.compare_digest(expected.hexdigest().encode(), received.lower().encode())


def read_transaction(
    transaction: dict[str, Any], integration_ids: list[int]
) -> PaymentResult | None:
    """Translate a genuine transaction; None when it says nothing about an order of ours.

    The order is named by Paymob's own order id only. ``merchant_order_id`` (our
    id) is NOT covered by the signature, and Paymob gives the student a signed copy
    of their transaction in the redirect address. Trusting it would let them send
    the copy again with the id of another unpaid order.
    """
    # Another integration (for example a test one) can't pay for our orders.
    if transaction.get("integration_id") not in integration_ids:
        return None
    order = transaction.get("order")
    if not isinstance(order, dict):
        return None
    try:
        amount = int(transaction["amount_cents"])
        payment_id = str(int(transaction["id"]))
        reference = str(int(order["id"]))
    except (KeyError, TypeError, ValueError):
        return None

    # A refund or cancellation is its own transaction with a parent, and "success"
    # there means the refund worked, so this is checked before "paid".
    outcome: Literal["paid", "declined", "reversed"]
    if any(transaction.get(k) for k in ("is_refunded", "is_voided", "has_parent_transaction")):
        # A refund that failed changed nothing.
        if transaction.get("success") is not True:
            return None
        outcome = "reversed"
    elif transaction.get("pending") is not False or transaction.get("is_auth") is True:
        # Not final: waiting for the student, or money only reserved on the card.
        return None
    else:
        outcome = "paid" if transaction.get("success") is True else "declined"
    return PaymentResult(
        provider=PaymobProvider.name,
        provider_ref=reference,
        payment_id=payment_id,
        outcome=outcome,
        amount_minor=amount,
        currency=str(transaction.get("currency")),
    )
