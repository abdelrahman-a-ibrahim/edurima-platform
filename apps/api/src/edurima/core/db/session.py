"""Async database engines and sessions.

Two session kinds are exposed:
- ``write_session``: the primary database, inside a transaction committed at the
  end of the request (rolled back on error).
- ``read_session``: the read replica when configured, otherwise the primary.
Repositories choose explicitly, so adding read replicas later is config only.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from edurima.core.config import Settings
from edurima.core.db import rls  # noqa: F401 (every session names its tenant to PostgreSQL)


@dataclass
class Database:
    """Holds the engines and session factories for one application instance."""

    write_engine: AsyncEngine
    read_engine: AsyncEngine
    write_factory: async_sessionmaker[AsyncSession]
    read_factory: async_sessionmaker[AsyncSession]

    async def dispose(self) -> None:
        """Close all pooled connections (called on application shutdown)."""
        await self.write_engine.dispose()
        if self.read_engine is not self.write_engine:
            await self.read_engine.dispose()


def _engine(url: str, settings: Settings) -> AsyncEngine:
    """Create an engine with small pools (PgBouncer does the real pooling)."""
    return create_async_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,  # drop dead connections after DB restarts/failovers
        echo=settings.db_echo,
    )


def create_database(settings: Settings) -> Database:
    """Build engines and session factories from settings.

    Args:
        settings: Application settings with the database URLs.

    Returns:
        A ``Database`` holding write and read engines.
    """
    # Primary engine for writes (and reads when no replica is configured).
    write_engine = _engine(str(settings.database_url), settings)
    # Read engine: a replica if configured, otherwise reuse the primary engine.
    read_engine = (
        _engine(str(settings.database_read_url), settings)
        if settings.database_read_url
        else write_engine
    )
    # expire_on_commit=False keeps loaded objects usable after commit (async-friendly).
    return Database(
        write_engine=write_engine,
        read_engine=read_engine,
        write_factory=async_sessionmaker(write_engine, expire_on_commit=False),
        read_factory=async_sessionmaker(read_engine, expire_on_commit=False),
    )


async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    """Yield a session in a transaction: commit on success, roll back on error.

    Args:
        factory: The session factory (write or read).

    Yields:
        An ``AsyncSession`` bound to an open transaction.
    """
    async with factory() as session, session.begin():
        yield session
