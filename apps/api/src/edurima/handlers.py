"""Registers every module's job handlers, event subscriptions and privacy hooks.

The worker calls ``register_all_handlers()`` at startup. Each module that
reacts to events has a ``handlers`` module imported here. The API calls
``register_privacy_modules()``: each module holding personal data has a
``privacy`` module (export and erasure, #159).
"""


def register_all_handlers() -> None:
    """Import all handler modules so their decorators and subscriptions register."""
    import edurima.core.queue.metrics
    import edurima.core.queue.retention
    import edurima.modules.auth.handlers
    import edurima.modules.billing.handlers
    import edurima.modules.cohorts.handlers
    import edurima.modules.community.handlers
    import edurima.modules.family.handlers
    import edurima.modules.homework.handlers
    import edurima.modules.instructors.handlers
    import edurima.modules.leads.handlers
    import edurima.modules.media.handlers
    import edurima.modules.notifications.handlers
    import edurima.modules.organisations.handlers
    import edurima.modules.protection.handlers
    import edurima.modules.reports.handlers  # noqa: F401


def register_privacy_modules() -> None:
    """Import every module's ``privacy`` file so its exporters and erasers register."""
    import edurima.modules.auth.privacy
    import edurima.modules.billing.privacy
    import edurima.modules.certificates.privacy
    import edurima.modules.cohorts.privacy
    import edurima.modules.community.privacy
    import edurima.modules.exercises.privacy
    import edurima.modules.family.privacy
    import edurima.modules.homework.privacy
    import edurima.modules.instructors.privacy
    import edurima.modules.leads.privacy
    import edurima.modules.learning.privacy
    import edurima.modules.organisations.privacy
    import edurima.modules.points.privacy
    import edurima.modules.protection.privacy
    import edurima.modules.reports.privacy
    import edurima.modules.reviews.privacy
    import edurima.modules.terms.privacy  # noqa: F401
