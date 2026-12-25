"""The payment provider port (#96).

Business logic talks to every gateway through ``PaymentProvider``. Adding a
gateway (Paymob #17, Paddle #31, a tenant's own account in phase 4) means
writing one adapter in ``providers/`` and registering it; checkout, orders and
enrollment code never change.
"""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from uuid import UUID


@dataclass(frozen=True)
class CheckoutRequest:
    """What a provider needs to start collecting a payment."""

    order_id: UUID
    amount_minor: int
    currency: str
    customer_email: str
    customer_name: str
    description: str
    customer_phone: str | None = None
    # Page of ours the student comes back to after a hosted payment.
    return_url: str = ""


@dataclass(frozen=True)
class CheckoutResult:
    """How the student completes payment.

    Either ``redirect_url`` (hosted payment page) or ``instructions`` (e.g. an
    InstaPay transfer), plus the provider's reference for this payment.
    """

    provider_ref: str
    redirect_url: str | None = None
    instructions: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PaymentResult:
    """What a provider reports about one payment. JSON-friendly: it travels as a job."""

    provider: str
    # The provider's reference of the order (``Order.provider_ref``) and of this payment.
    provider_ref: str
    payment_id: str
    # "reversed": refunded or cancelled at the provider.
    outcome: Literal["paid", "declined", "reversed"]
    amount_minor: int
    currency: str


class PaymentProviderError(Exception):
    """The gateway is unreachable or refused; the message never holds personal data."""


class PaymentProvider(Protocol):
    """A payment gateway adapter."""

    # Stable identifier stored on orders, e.g. "instapay" or "paymob".
    name: str
    # Currencies this provider can charge.
    currencies: frozenset[str]
    # How long a pending order from this provider holds a seat, in minutes.
    hold_minutes: int
    # True when the student pays on the provider's own page. That needs a network
    # call, so it happens after the order is saved (``service.start_payment``) and
    # a slow gateway never keeps seats locked. False: checkout returns instructions.
    hosted: bool

    async def create_checkout(self, request: CheckoutRequest) -> CheckoutResult:
        """Start a payment and return how the student completes it.

        Raises:
            PaymentProviderError: The gateway can't be used right now.
        """
        ...

    async def find_payment(self, provider_ref: str) -> PaymentResult | None:
        """What happened to an order, asked by its reference (#103); None if nothing yet.

        Raises:
            PaymentProviderError: The gateway can't be asked right now.
        """
        ...
