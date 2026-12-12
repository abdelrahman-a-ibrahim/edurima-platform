"""The payment provider port (#96).

Business logic talks to every gateway through ``PaymentProvider``. Adding a
gateway (Paymob #17, Paddle #31, a tenant's own account in phase 4) means
writing one adapter in ``providers/`` and registering it; checkout, orders and
enrollment code never change.
"""

from dataclasses import dataclass, field
from typing import Any, Protocol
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


@dataclass(frozen=True)
class CheckoutResult:
    """How the student completes payment.

    Either ``redirect_url`` (hosted payment page) or ``instructions`` (e.g. an
    InstaPay transfer), plus the provider's reference for this payment.
    """

    provider_ref: str
    redirect_url: str | None = None
    instructions: dict[str, Any] = field(default_factory=dict)


class PaymentProvider(Protocol):
    """A payment gateway adapter."""

    # Stable identifier stored on orders, e.g. "instapay" or "paymob".
    name: str
    # Currencies this provider can charge.
    currencies: frozenset[str]
    # How long a pending order from this provider holds a seat, in minutes.
    hold_minutes: int

    async def create_checkout(self, request: CheckoutRequest) -> CheckoutResult:
        """Start a payment and return how the student completes it."""
        ...
