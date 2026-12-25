"""Academies are kept apart by PostgreSQL itself, and found by host name (#37)."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.db.base import Base
from edurima.core.db.rls import POLICY, QUEUE_TABLES
from edurima.core.ids import new_id
from edurima.core.queue.periodic import PeriodicRunner
from edurima.core.queue.registry import PeriodicTask
from edurima.core.tenancy import (
    all_tenants,
    current_tenant,
    reset_current_tenant,
    set_current_tenant,
)
from edurima.core.tenants.models import Tenant
from edurima.core.tenants.resolver import hosts_of
from edurima.main import create_app
from edurima.models import import_all_models
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.catalog.models import Course
from tests.conftest import TEST_DATABASE_URL, requires_db

pytestmark = requires_db

Maker = async_sessionmaker[AsyncSession]


@pytest.fixture
async def maker() -> AsyncIterator[Maker]:
    """Sessions that share one connection, as a pool gives it from one user to the next."""
    engine = create_async_engine(TEST_DATABASE_URL, pool_size=1, max_overflow=0)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


class _As:
    """Work as ``tenant`` inside a ``with`` block."""

    def __init__(self, tenant: UUID) -> None:
        self.tenant = tenant

    def __enter__(self) -> None:
        self.token = set_current_tenant(self.tenant)

    def __exit__(self, *_: object) -> None:
        reset_current_tenant(self.token)


@pytest.fixture
async def academies(maker: Maker) -> AsyncIterator[tuple[UUID, UUID]]:
    """Two academies with a course each."""
    ids = (new_id(), new_id())
    async with maker() as s, s.begin():
        for tenant in ids:
            name = f"rls-{tenant.hex[-12:]}"
            s.add(Tenant(id=tenant, name="T", slug=name, primary_domain=f"www.{name}.example"))
    for tenant in ids:
        with _As(tenant):
            async with maker() as s, s.begin():
                s.add(Course(tenant_id=tenant, slug="k8s", title_en="K", title_ar="ك"))
    yield ids
    with all_tenants():
        async with maker() as s, s.begin():
            await s.execute(delete(Course).where(Course.tenant_id.in_(ids)))
            await s.execute(delete(Tenant).where(Tenant.id.in_(ids)))


async def _tenants_seen(maker: Maker) -> set[UUID]:
    """Whose courses a query that forgot its tenant filter returns."""
    async with maker() as s:
        return set(await s.scalars(select(Course.tenant_id)))


async def test_every_tenant_table_is_protected(maker: Maker) -> None:
    """A new table without a policy fails here: run ``enable_rls`` in its migration."""
    import_all_models()
    expected = {t.name for t in Base.metadata.tables.values() if "tenant_id" in t.c} - QUEUE_TABLES
    async with maker() as s:
        protected = set(
            await s.scalars(
                text(
                    "SELECT c.relname FROM pg_class c JOIN pg_policy p ON p.polrelid = c.oid "
                    "WHERE c.relrowsecurity AND c.relforcerowsecurity AND p.polname = :policy"
                ),
                {"policy": POLICY},
            )
        )
        bypass = await s.scalar(
            text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
        )
    # "test_widgets" is a throwaway table of another test.
    assert expected - {"test_widgets"} == protected
    # Otherwise the whole suite would run without the policies.
    assert bypass is False


async def test_a_forgotten_filter_shows_one_academy(
    maker: Maker, academies: tuple[UUID, UUID]
) -> None:
    a, b = academies
    with _As(a):
        assert await _tenants_seen(maker) == {a}
    with _As(b):
        assert await _tenants_seen(maker) == {b}
    # Without a tenant: nothing, although the connection worked for B a moment ago.
    assert await _tenants_seen(maker) == set()
    with all_tenants():
        assert {a, b} <= await _tenants_seen(maker)
    assert await _tenants_seen(maker) == set()


async def test_another_academys_rows_cannot_be_written(
    maker: Maker, academies: tuple[UUID, UUID]
) -> None:
    a, b = academies
    with _As(a):
        with pytest.raises(ProgrammingError, match="row-level security"):
            async with maker() as s, s.begin():
                s.add(Course(tenant_id=b, slug="mine", title_en="K", title_ar="ك"))
        # Giving one of our rows away is refused, too.
        with pytest.raises(ProgrammingError, match="row-level security"):
            async with maker() as s, s.begin():
                await s.execute(update(Course).values(tenant_id=b))
        async with maker() as s, s.begin():
            await s.execute(update(Course).values(title_en="changed"))
            # The setting survives a savepoint that is undone.
            async with s.begin_nested() as savepoint:
                await savepoint.rollback()
            assert set(await s.scalars(select(Course.tenant_id))) == {a}
    with _As(b):
        async with maker() as s:
            assert await s.scalar(select(Course.title_en)) == "K"


async def test_periodic_tasks_run_in_every_academy(
    maker: Maker, academies: tuple[UUID, UUID]
) -> None:
    ran: list[UUID] = []

    async def per_tenant(session: AsyncSession) -> int:
        assert set(await session.scalars(select(Course.tenant_id))) <= {current_tenant()}
        ran.append(current_tenant())
        # One academy's failure must not stop the others.
        if current_tenant() == academies[0]:
            raise RuntimeError("boom")
        return 1

    task = PeriodicTask(f"t.each.{uuid4().hex}", 0, per_tenant)
    await PeriodicRunner([task], DEFAULT_TENANT_ID).run_due(maker)
    assert set(academies) <= set(ran)

    seen: set[UUID] = set()

    async def system(session: AsyncSession) -> int:
        seen.update(await session.scalars(select(Course.tenant_id)))
        return 0

    task = PeriodicTask(f"t.once.{uuid4().hex}", 0, system, per_tenant=False)
    await PeriodicRunner([task], DEFAULT_TENANT_ID).run_due(maker)
    assert set(academies) <= seen


# --- Host names -----------------------------------------------------------------------------
def test_hosts_of_a_domain() -> None:
    assert hosts_of("WWW.Academy.com") == {"academy.com", "www.academy.com", "api.academy.com"}


async def test_requests_belong_to_the_academy_of_their_host(
    academies: tuple[UUID, UUID], settings: Settings
) -> None:
    a, b = academies
    host_a, host_b = (f"api.rls-{t.hex[-12:]}.example" for t in academies)

    def token(tenant: UUID) -> dict[str, str]:
        issued = issue_access_token(
            settings,
            user_id=uuid4(),
            tenant_id=tenant,
            role="admin",
            session_id=uuid4(),
            mfa=True,
        )
        return {"Authorization": f"Bearer {issued}"}

    with TestClient(create_app(settings.model_copy(update={"redis_url": None}))) as client:

        def courses(host: str, tenant: UUID) -> int | list[str]:
            r = client.get("/admin/courses", headers={"Host": host, **token(tenant)})
            return [c["id"] for c in r.json()] if r.status_code == 200 else r.status_code

        in_a, in_b = courses(host_a, a), courses(f"{host_b}:443", b)
        assert isinstance(in_a, list) and isinstance(in_b, list)
        assert len(in_a) == len(in_b) == 1 and in_a != in_b
        # An admin of one academy is nobody in the other, or on an unknown host.
        assert courses(host_b, a) == 401
        assert courses("unknown.example", a) == 401
        # Everything else is Edurima.
        assert isinstance(courses("10.0.0.7:8000", DEFAULT_TENANT_ID), list)
