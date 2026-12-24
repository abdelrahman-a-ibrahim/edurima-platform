"""Paymob (Egypt) payment gateway: cards, Meeza and mobile wallets (#101).

Plain HTTP calls to Paymob's documented Intention API, so no SDK is added. The
student pays on Paymob's own page: card data never reaches our servers.

Test and live use the same addresses. The keys and the integration ids decide
the mode, and they come from configuration.
"""

import secrets
from typing import Any
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

from edurima.modules.billing.ports import CheckoutRequest, CheckoutResult, PaymentProviderError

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
            # Comes back in the webhook as merchant_order_id. The random tail keeps it
            # unique when an attempt is repeated after a network error.
            "special_reference": f"{request.order_id}_{secrets.token_hex(4)}",
            "notification_url": self._notification_url,
            "redirection_url": request.return_url,
        }
