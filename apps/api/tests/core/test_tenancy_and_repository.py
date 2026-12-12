"""Tenant isolation in the repository base, and migrations."""

from collections.abc import AsyncIterator
from uuid import UUID

import pytest
from sqlalchemy import String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.errors import TenantMissingError
from edurima.core.repository import TenantRepository
from edurima.core.tenancy import current_tenant, reset_current_tenant, set_current_tenant
from tests.conftest import TEST_DATABASE_URL, make_tenant, requires_db


class Widget(IdMixin, TimestampMixin, TenantMixin, Base):
    """Throwaway tenant-owned model used only by these tests."""

    __tablename__ = "test_widgets"
    name: Mapped[str] = mapped_column(String(50))


class WidgetRepository(TenantRepository[Widget]):
    """Repository under test."""

    model = Widget


def test_current_tenant_outside_context_raises() -> None:
    # Accessing tenant data without a tenant is a bug and must fail loudly.
    with pytest.raises(TenantMissingError):
        current_tenant()


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    """A session on a fresh test_widgets table; all rows are rolled back afterwards."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Widget.__table__.create, checkfirst=True)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
        await s.rollback()
    async with engine.begin() as conn:
        await conn.run_sync(Widget.__table__.drop, checkfirst=True)
    await engine.dispose()


def _as_tenant(tenant: UUID):  # type: ignore[no-untyped-def]
    """Context helper: bind ``tenant`` while a block runs."""

    class _Ctx:
        def __enter__(self) -> None:
            self.token = set_current_tenant(tenant)

        def __exit__(self, *exc: object) -> None:
            reset_current_tenant(self.token)

    return _Ctx()


@requires_db
async def test_tenant_cannot_see_other_tenant_data(session: AsyncSession) -> None:
    tenant_a, tenant_b = await make_tenant(session), await make_tenant(session)
    repo = WidgetRepository(session)

    # Tenant A creates a widget; the repository stamps tenant A automatically.
    with _as_tenant(tenant_a):
        widget = await repo.add(Widget(name="a-widget"))
        assert widget.tenant_id == tenant_a
        assert await repo.get(widget.id) is not None

    # Tenant B cannot read it, even knowing its exact id.
    with _as_tenant(tenant_b):
        assert await repo.get(widget.id) is None
        assert (await repo.list_page()).items == []


@requires_db
async def test_keyset_pagination_walks_all_rows(session: AsyncSession) -> None:
    with _as_tenant(await make_tenant(session)):
        repo = WidgetRepository(session)
        for i in range(5):
            await repo.add(Widget(name=f"w{i}"))

        # Walk pages of 2 until the cursor runs out.
        seen: list[str] = []
        cursor = None
        while True:
            page = await repo.list_page(limit=2, cursor=cursor)
            seen += [w.name for w in page.items]
            if page.next_cursor is None:
                break
            cursor = page.next_cursor

    # Every row is returned exactly once, in creation order.
    assert seen == ["w0", "w1", "w2", "w3", "w4"]
