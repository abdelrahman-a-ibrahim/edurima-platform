"""Shared pytest fixtures.

Database tests use the PostgreSQL at ``DATABASE_URL`` (CI provides one). When no
database is reachable they are skipped, so the rest of the suite still runs on
any machine.
"""

import asyncio
import os
import time
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.ids import new_id
from edurima.core.tenancy import all_tenants
from edurima.core.tenants.models import Tenant
from edurima.modules.terms.service import TERMS_VERSION

# Never the development database by default: tests commit rows and empty the job
# queue. Without a reachable "edurima_test" the database tests are skipped.
_ADMIN_URL = os.environ.get(
    "DATABASE_URL", "postgresql+asyncpg://edurima:edurima-dev-only@localhost:5432/edurima_test"
)


def _database_reachable(url: str) -> bool:
    """Return True if a PostgreSQL server answers at ``url`` within 2 seconds."""

    async def probe() -> bool:
        engine = create_async_engine(url)
        try:
            async with asyncio.timeout(2), engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:  # noqa: BLE001
            return False
        finally:
            await engine.dispose()

    return asyncio.run(probe())


def _copy_for_worker(admin_url: str, worker: str) -> str:
    """Copy the migrated database for one parallel worker; returns the copy's address.

    Tests commit rows and empty the job queue, so workers (``pytest -n 4``) must not
    share a database. The copy is made fresh each run.
    """

    async def copy() -> None:
        # Connected to "postgres": a database in use cannot be copied.
        server = make_url(admin_url).set(database="postgres")
        engine = create_async_engine(server, isolation_level="AUTOCOMMIT")
        try:
            async with engine.connect() as conn:
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
                await conn.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{source}"'))
        finally:
            await engine.dispose()

    source = make_url(admin_url).database
    name = f"{source}_{worker}"
    asyncio.run(copy())
    return make_url(admin_url).set(database=name).render_as_string(hide_password=False)


# pytest-xdist names its workers gw0, gw1, … Without it there is one process and no copy.
# A worker asks the server, not the source database: a connection there blocks the copy.
_WORKER = os.environ.get("PYTEST_XDIST_WORKER")
if _WORKER and _database_reachable(
    make_url(_ADMIN_URL).set(database="postgres").render_as_string(hide_password=False)
):
    _ADMIN_URL = _copy_for_worker(_ADMIN_URL, _WORKER)

# What a form sends when the person ticked "I agree" (#486).
AGREED = {"version": TERMS_VERSION, "locale": "en"}

DB_AVAILABLE = _database_reachable(_ADMIN_URL)

# The role the tests work with. Row-level security (#37) does not bind superusers,
# and the one that Docker's Postgres creates is a superuser. Production's is not.
_TEST_ROLE, _TEST_PASSWORD = "edurima_app_test", "test-only"


def _ordinary_role(admin_url: str) -> str:
    """Create the ordinary role if needed; returns the database address that uses it."""

    async def prepare() -> None:
        engine = create_async_engine(admin_url)
        try:
            async with engine.begin() as conn:
                # Two test runs at once must not both create it.
                await conn.execute(text("SELECT pg_advisory_xact_lock(37)"))
                if not await conn.scalar(
                    text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": _TEST_ROLE}
                ):
                    await conn.execute(
                        text(f"CREATE ROLE {_TEST_ROLE} LOGIN PASSWORD '{_TEST_PASSWORD}'")
                    )
                # Some tests make a table of their own.
                await conn.execute(text(f"GRANT CREATE ON SCHEMA public TO {_TEST_ROLE}"))
                for kind in ("TABLES", "SEQUENCES"):
                    await conn.execute(
                        text(f"GRANT ALL ON ALL {kind} IN SCHEMA public TO {_TEST_ROLE}")
                    )
        finally:
            await engine.dispose()

    asyncio.run(prepare())
    url = make_url(admin_url).set(username=_TEST_ROLE, password=_TEST_PASSWORD)
    return url.render_as_string(hide_password=False)


# For tests that use a connection without a session: it works as Edurima.
AS_EDURIMA = {"server_settings": {"app.tenant_id": str(DEFAULT_TENANT_ID)}}

TEST_DATABASE_URL = _ordinary_role(_ADMIN_URL) if DB_AVAILABLE else _ADMIN_URL

# Mark for tests that need a real database.
requires_db = pytest.mark.skipif(not DB_AVAILABLE, reason="no PostgreSQL at DATABASE_URL")


@pytest.fixture(autouse=True)
def _one_rate_limit_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep each test inside one rate limit window.

    Limits count per minute of the clock. A test that sent its requests around a
    full minute started again from zero, and never reached the limit.
    """
    start = time.time()
    clock = SimpleNamespace(time=lambda: start, monotonic=time.monotonic)
    monkeypatch.setattr("edurima.core.cache.port.time", clock)


@pytest.fixture(autouse=True)
def _close_clients(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Close the apps a test left open, with their database connections.

    Many tests start several clients. Left open, four parallel workers used up all
    of PostgreSQL's 100 connections and a random test failed.
    """
    started: list[TestClient] = []
    enter, leave = TestClient.__enter__, TestClient.__exit__

    def entered(self: TestClient) -> TestClient:
        """Remember who started."""
        started.append(self)
        return enter(self)

    def left(self: TestClient, *args: Any) -> None:
        """Forget who closed by themselves."""
        if self in started:
            started.remove(self)
        leave(self, *args)

    monkeypatch.setattr(TestClient, "__enter__", entered)
    monkeypatch.setattr(TestClient, "__exit__", left)
    yield
    for client in reversed(started.copy()):
        client.__exit__(None, None, None)


@pytest.fixture
def settings() -> Settings:
    """Settings for tests: test environment, test database, JSON logs off."""
    return Settings(
        edurima_env="test",
        database_url=TEST_DATABASE_URL,
        log_pretty=True,
        storage_backend="memory",
    )


async def make_tenant(session: AsyncSession) -> UUID:
    """Insert a throwaway tenant (rolled back with the test) and return its id."""
    tenant_id = new_id()
    session.add(Tenant(id=tenant_id, name="Test", slug=f"t-{tenant_id.hex[:12]}", branding={}))
    await session.flush()
    return tenant_id


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """A session on the migrated test database; everything is rolled back afterwards."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        # These tests make throwaway tenants, so the transaction may see them all.
        with all_tenants():
            await session.connection()
        yield session
        await session.rollback()
    await engine.dispose()
