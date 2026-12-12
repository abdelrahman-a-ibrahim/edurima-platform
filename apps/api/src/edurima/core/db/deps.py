"""FastAPI dependencies that provide request-scoped database sessions.

Usage in a route or service dependency::

    async def handler(session: WriteSession) -> ...:
        ...

The ``Database`` instance is created once at startup and stored on
``app.state.db`` (see ``edurima.main``).
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.session import Database, session_scope


def get_database(request: Request) -> Database:
    """Return the application's ``Database`` from ``app.state``."""
    db: Database = request.app.state.db
    return db


async def get_write_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a transactional session on the primary database."""
    async for session in session_scope(get_database(request).write_factory):
        yield session


async def get_read_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a session on the read replica (or the primary when none is configured)."""
    async for session in session_scope(get_database(request).read_factory):
        yield session


# Type aliases so route signatures stay short and consistent.
WriteSession = Annotated[AsyncSession, Depends(get_write_session)]
ReadSession = Annotated[AsyncSession, Depends(get_read_session)]
