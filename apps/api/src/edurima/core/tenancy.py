"""Tenant context: which academy the current request belongs to.

Every request runs inside exactly one tenant, found from its host name
(``core.tenants.resolver``, #37); Edurima itself is the default. The tenant is
stored in a context variable so repositories can enforce it without passing it
through every function, and PostgreSQL enforces it again (``core.db.rls``).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from uuid import UUID

from edurima.core.errors import TenantMissingError

# The tenant of the current request (None outside a request, e.g. in scripts).
_current_tenant: ContextVar[UUID | None] = ContextVar("current_tenant", default=None)


# True in the few system tasks that work for every tenant at once.
_all_tenants: ContextVar[bool] = ContextVar("all_tenants", default=False)


def set_current_tenant(tenant_id: UUID) -> Token[UUID | None]:
    """Bind ``tenant_id`` to the current context and return a reset token."""
    return _current_tenant.set(tenant_id)


def reset_current_tenant(token: Token[UUID | None]) -> None:
    """Restore the previous tenant (used by middleware after the request)."""
    _current_tenant.reset(token)


def current_tenant() -> UUID:
    """Return the current tenant, or raise if none is bound.

    Raises:
        TenantMissingError: Code tried to access tenant data outside a tenant
            context. This is a programming error and must never be ignored.
    """
    tenant = _current_tenant.get()
    if tenant is None:
        raise TenantMissingError()
    return tenant


def peek_tenant() -> UUID | None:
    """The current tenant, or None. Only for the database session, which then shows nothing."""
    return _current_tenant.get()


@contextmanager
def all_tenants() -> Iterator[None]:
    """Let the transactions started inside see every tenant's rows.

    For system tasks such as the transcoder, never while handling a request.
    """
    token = _all_tenants.set(True)
    try:
        yield
    finally:
        _all_tenants.reset(token)


def sees_all_tenants() -> bool:
    """Whether the code runs inside ``all_tenants``."""
    return _all_tenants.get()
