"""Declarative base and shared column mixins for every database model.

Every table gets:
- ``id``: UUIDv7 primary key (see ``core.ids``)
- ``created_at`` / ``updated_at``: timezone-aware timestamps set by the database
- ``tenant_id`` (via ``TenantMixin``): the academy that owns the row, required
  on every business table so multi-tenancy and sharding stay possible.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, MetaData, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

from edurima.core.ids import new_id

# Deterministic constraint names, so Alembic migrations are stable and readable
# (e.g. "fk_users_tenant_id_tenants" instead of database-generated names).
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Root class for all ORM models; holds the shared metadata."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class IdMixin:
    """UUIDv7 primary key generated in the application (no DB sequence)."""

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=new_id)


class TimestampMixin:
    """Creation and last-update timestamps, maintained by PostgreSQL."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class TenantMixin:
    """Owning tenant (academy). Indexed because almost every query filters on it."""

    @declared_attr
    def tenant_id(cls) -> Mapped[UUID]:  # noqa: N805 (SQLAlchemy declared_attr uses cls)
        """Tenant foreign key column; a tenant with data can never be deleted by accident."""
        return mapped_column(
            PG_UUID(as_uuid=True),
            ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        )
