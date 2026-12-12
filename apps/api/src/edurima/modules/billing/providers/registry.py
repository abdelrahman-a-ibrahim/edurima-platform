"""Chooses provider adapters by name (configured per deployment, later per tenant)."""

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError
from edurima.modules.billing.ports import PaymentProvider
from edurima.modules.billing.providers.instapay import InstaPayProvider


def get_provider(name: str, settings: Settings) -> PaymentProvider:
    """Return the adapter for ``name``.

    Raises:
        BadRequestError: Unknown or not-yet-enabled provider.
    """
    # Paymob (#17) and Paddle (#31) are added here when their adapters exist.
    providers: dict[str, PaymentProvider] = {"instapay": InstaPayProvider(settings)}
    if name not in providers:
        raise BadRequestError("This payment method is not available.", reason="unknown_provider")
    return providers[name]
