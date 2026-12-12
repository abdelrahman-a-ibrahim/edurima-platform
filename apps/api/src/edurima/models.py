"""Model registry for Alembic.

``import_all_models`` imports every module that defines ORM models so their
tables are registered on ``Base.metadata`` before autogenerate runs. Add each
new module's ``models`` import here when the module gets tables (#72-#74).
"""


def import_all_models() -> None:
    """Import all model modules (no tables exist yet; added in #72-#74)."""
