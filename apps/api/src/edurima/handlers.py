"""Registers every module's job handlers and event subscriptions.

The worker calls ``register_all_handlers()`` at startup. Each module that
reacts to events has a ``handlers`` module imported here.
"""


def register_all_handlers() -> None:
    """Import all handler modules so their decorators and subscriptions register."""
    import edurima.modules.billing.handlers
    import edurima.modules.cohorts.handlers
    import edurima.modules.notifications.handlers  # noqa: F401
