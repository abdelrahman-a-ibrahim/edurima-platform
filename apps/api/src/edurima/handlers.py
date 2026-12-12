"""Registers every module's job handlers and event subscriptions.

The worker calls ``register_all_handlers()`` at startup. Each module that
reacts to events gets a ``handlers`` module imported here (e.g.
``edurima.modules.notifications.handlers`` in #109).
"""


def register_all_handlers() -> None:
    """Import all handler modules so their decorators register them."""
    # No module handlers yet; added with notifications (#109) and billing (#100).
