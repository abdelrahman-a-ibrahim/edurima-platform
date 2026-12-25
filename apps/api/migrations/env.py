"""Alembic migration environment (async).

Reads the database URL from application settings (environment variables):
``MIGRATION_DATABASE_URL`` (direct to Postgres, #136) when set, otherwise
``DATABASE_URL``. Targets
``Base.metadata`` so ``alembic revision --autogenerate`` sees every model.
Migration rule: expand -> migrate data -> contract; never drop or rename a column
in the same release that stops using it (see docs/architecture/scalability.md).
"""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from edurima.core.config import get_settings
from edurima.core.db.base import Base
from edurima.core.db.wait import connect_with_retry
from edurima.models import import_all_models

# Import every model module so its tables are registered on Base.metadata.
import_all_models()
target_metadata = Base.metadata


def _url() -> str:
    """Database URL for migrations: the direct one when set (not PgBouncer)."""
    settings = get_settings()
    return str(settings.migration_database_url or settings.database_url)


def run_migrations_offline() -> None:
    """Emit SQL to stdout without a database connection (`alembic upgrade --sql`)."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_sync(connection: Connection) -> None:
    """Run migrations on a synchronous connection (called inside the async engine)."""
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Connect with the async driver and run migrations.

    Only the first connection is retried (#309); a failed migration is not.
    """
    engine = create_async_engine(
        _url(),
        # Data migrations change every tenant's rows (core.db.rls). This works on the
        # direct connection only; PgBouncer refuses unknown startup settings.
        connect_args={"server_settings": {"app.all_tenants": "on"}},
    )
    connection = await connect_with_retry(engine)
    try:
        await connection.run_sync(_run_sync)
    finally:
        await connection.close()
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
