"""Tenant context: which academy the current request belongs to.

Every request runs inside exactly one tenant. Today that is always Edurima
(``settings.default_tenant_id``); in phase 4 (#37) the tenant is resolved from
the request host name. The tenant is stored in a context variable so
repositories can enforce it without passing it through every function.
"""

from contextvars import ContextVar, Token
from uuid import UUID

from edurima.core.errors import TenantMissingError

# The tenant of the current request (None outside a request, e.g. in scripts).
_current_tenant: ContextVar[UUID | None] = ContextVar("current_tenant", default=None)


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
