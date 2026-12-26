"""Model registry for Alembic.

``import_all_models`` imports every module that defines ORM models so their
tables are registered on ``Base.metadata`` before autogenerate runs. Add a new
module's ``models`` import here whenever it gets tables.
"""


def import_all_models() -> None:
    """Import all model modules (order doesn't matter; FKs resolve by table name)."""
    import edurima.core.queue.models
    import edurima.core.tenants.models
    import edurima.modules.admin.models
    import edurima.modules.auth.models
    import edurima.modules.billing.models
    import edurima.modules.catalog.models
    import edurima.modules.certificates.models
    import edurima.modules.cohorts.models
    import edurima.modules.community.models
    import edurima.modules.exercises.models
    import edurima.modules.family.models
    import edurima.modules.games.models
    import edurima.modules.homework.models
    import edurima.modules.instructors.models
    import edurima.modules.leads.models
    import edurima.modules.learning.models
    import edurima.modules.media.models
    import edurima.modules.notifications.models
    import edurima.modules.organisations.models
    import edurima.modules.points.models
    import edurima.modules.protection.models
    import edurima.modules.reports.models
    import edurima.modules.reviews.models
    import edurima.modules.terms.models  # noqa: F401
