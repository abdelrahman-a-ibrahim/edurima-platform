"""InstaPay (manual bank transfer) provider (#105).

Zero fees and available from day one. The student transfers the exact amount
to Edurima's InstaPay address, mentioning a unique reference code, then submits
the transfer reference. An admin confirms the money arrived and marks the order
paid (#107). There is no webhook; seats are held longer to allow the check.
"""

import secrets
from typing import Any

from edurima.modules.billing.ports import CheckoutRequest, CheckoutResult, PaymentResult
from edurima.modules.billing.transfers import TransferRules

# Unambiguous characters (no 0/O, 1/I/L) so codes are easy to type from a phone.
_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def new_reference_code() -> str:
    """Return a short unique-enough code like "EDU-7K3M9Q" (31^6 ≈ 887 million)."""
    return "EDU-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def instructions(
    rules: TransferRules, *, amount_minor: int, currency: str, code: str | None
) -> dict[str, Any]:
    """What the order page and the email need to explain the transfer."""
    return {
        "method": "instapay",
        "pay_to": rules.address,
        "holder": rules.holder,
        "amount_minor": amount_minor,
        "currency": currency,
        "reference_code": code,
    }


class InstaPayProvider:
    """Manual InstaPay transfers, confirmed by an admin."""

    name = "instapay"
    currencies = frozenset({"EGP"})
    hosted = False

    def __init__(self, rules: TransferRules) -> None:
        """Take the address and the times that count now (#484)."""
        self.rules = rules
        self.hold_minutes = rules.hold_hours * 60

    async def create_checkout(self, request: CheckoutRequest) -> CheckoutResult:
        """Return transfer instructions with a unique reference code."""
        code = new_reference_code()
        return CheckoutResult(
            provider_ref=code,
            instructions=instructions(
                self.rules, amount_minor=request.amount_minor, currency=request.currency, code=code
            ),
        )

    async def find_payment(self, provider_ref: str) -> PaymentResult | None:
        """A transfer can't be looked up: an admin confirms it."""
        return None
