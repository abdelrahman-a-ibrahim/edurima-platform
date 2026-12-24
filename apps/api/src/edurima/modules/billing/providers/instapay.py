"""InstaPay (manual bank transfer) provider (#105).

Zero fees and available from day one. The student transfers the exact amount
to Edurima's InstaPay address, mentioning a unique reference code, then submits
the transfer reference. An admin confirms the money arrived and marks the order
paid (#107). There is no webhook; seats are held longer to allow the check.
"""

import secrets

from edurima.core.config import Settings
from edurima.modules.billing.ports import CheckoutRequest, CheckoutResult, PaymentResult

# Unambiguous characters (no 0/O, 1/I/L) so codes are easy to type from a phone.
_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def new_reference_code() -> str:
    """Return a short unique-enough code like "EDU-7K3M9Q" (31^6 ≈ 887 million)."""
    return "EDU-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


class InstaPayProvider:
    """Manual InstaPay transfers, confirmed by an admin."""

    name = "instapay"
    currencies = frozenset({"EGP"})
    hosted = False

    def __init__(self, settings: Settings) -> None:
        """Read the InstaPay address and hold time from settings."""
        self.handle = settings.instapay_handle
        self.hold_minutes = settings.instapay_hold_hours * 60

    async def create_checkout(self, request: CheckoutRequest) -> CheckoutResult:
        """Return transfer instructions with a unique reference code."""
        code = new_reference_code()
        return CheckoutResult(
            provider_ref=code,
            instructions={
                "method": "instapay",
                "pay_to": self.handle,
                "amount_minor": request.amount_minor,
                "currency": request.currency,
                "reference_code": code,
            },
        )

    async def find_payment(self, provider_ref: str) -> PaymentResult | None:
        """A transfer can't be looked up: an admin confirms it."""
        return None
