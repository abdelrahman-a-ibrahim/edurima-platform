"""Chooses provider adapters by name (configured per deployment, later per tenant)."""

from edurima.adapters.paymob import PaymobProvider
from edurima.core.config import Settings
from edurima.core.errors import BadRequestError
from edurima.modules.billing.ports import PaymentProvider
from edurima.modules.billing.providers.instapay import InstaPayProvider


def get_provider(name: str, settings: Settings) -> PaymentProvider:
    """Return the adapter for ``name``.

    Raises:
        BadRequestError: Unknown or not-yet-enabled provider.
    """
    providers: dict[str, PaymentProvider] = {}
    # Off in production until our own address is set, so nobody pays the example one.
    if settings.instapay_enabled:
        providers["instapay"] = InstaPayProvider(settings)
    # Paymob exists only where its account is configured (#101). Paddle (#31) comes later.
    if settings.paymob_secret_key and settings.paymob_api_key and settings.paymob_enabled:
        providers["paymob"] = PaymobProvider(
            secret_key=settings.paymob_secret_key,
            api_key=settings.paymob_api_key,
            public_key=settings.paymob_public_key or "",
            integration_ids=settings.paymob_integration_ids,
            notification_url=settings.paymob_notification_url,
            hold_minutes=settings.card_hold_minutes,
            api_url=settings.paymob_api_url,
            checkout_url=settings.paymob_checkout_url,
        )
    if name not in providers:
        raise BadRequestError("This payment method is not available.", reason="unknown_provider")
    return providers[name]
