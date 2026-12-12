"""Tenant-scoped repository base class.

All data access for tenant-owned models goes through a repository that
subclasses ``TenantRepository``. It adds ``tenant_id = current tenant`` to every
query and stamps it on every insert, so one academy can never read or modify
another academy's data, even if a caller forgets to filter.
"""

from collections.abc import Sequence
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.base import Base
from edurima.core.pagination import Page, decode_cursor, encode_cursor
from edurima.core.tenancy import current_tenant


class TenantRepository[ModelT: Base]:
    """Generic CRUD helpers that always enforce the current tenant.

    Subclasses set ``model`` and add domain-specific queries built on
    ``self.scoped()``, never on a bare ``select(...)``.
    """

    model: ClassVar[type[Any]]

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to a request-scoped session."""
        self.session = session

    def scoped(self) -> Select[ModelT]:
        """Return a SELECT on the model already filtered by the current tenant."""
        # current_tenant() raises if no tenant is bound, so unscoped queries are impossible.
        stmt: Select[ModelT] = select(self.model).where(self.model.tenant_id == current_tenant())
        return stmt

    async def get(self, entity_id: UUID) -> ModelT | None:
        """Return the entity with ``entity_id`` in the current tenant, or None."""
        result = await self.session.execute(self.scoped().where(self.model.id == entity_id))
        return result.scalar_one_or_none()

    async def add(self, entity: ModelT) -> ModelT:
        """Insert ``entity`` stamped with the current tenant and flush it."""
        # The tenant always comes from the context, never from the caller.
        entity.tenant_id = current_tenant()  # type: ignore[attr-defined]
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def list_page(self, *, limit: int = 20, cursor: str | None = None) -> Page[ModelT]:
        """Return one page of entities ordered by ``id`` (UUIDv7 = creation order).

        Uses keyset pagination (``id > last_seen_id``), which stays fast on huge
        tables, unlike ``OFFSET``.

        Args:
            limit: Maximum number of items to return (1-100).
            cursor: Opaque cursor from the previous page, or None for the first page.

        Returns:
            A ``Page`` with the items and the cursor for the next page (None at the end).
        """
        # Clamp the page size so clients can't request huge pages.
        limit = max(1, min(limit, 100))
        stmt = self.scoped().order_by(self.model.id).limit(limit + 1)
        # Continue after the last item of the previous page.
        if cursor:
            stmt = stmt.where(self.model.id > decode_cursor(cursor))
        rows: Sequence[ModelT] = (await self.session.execute(stmt)).scalars().all()
        # We fetched one extra row only to know whether another page exists.
        has_more = len(rows) > limit
        items = list(rows[:limit])
        next_cursor = encode_cursor(items[-1].id) if has_more and items else None  # type: ignore[attr-defined]
        return Page(items=items, next_cursor=next_cursor)
