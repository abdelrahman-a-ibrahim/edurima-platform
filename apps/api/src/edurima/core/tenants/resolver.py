"""Finds the academy a request is for from its host name (#37).

``academy.com`` as a tenant's ``primary_domain`` answers for ``academy.com``,
``www.academy.com`` and ``api.academy.com``. Any other host (our own domain,
health checks by IP address, localhost) belongs to the default tenant. Picking
a tenant gives no access: a session is only valid in the tenant that issued it.
"""

import asyncio
import time
from uuid import UUID

from sqlalchemy import select

from edurima.core.db.session import Database
from edurima.core.logging import get_logger
from edurima.core.tenants.models import Tenant

log = get_logger(__name__)

# A new or moved domain works after this many seconds, in every process.
_FRESH_SECONDS = 60
# After a failed load, the old answers stay valid this long before trying again.
_RETRY_SECONDS = 5
_LOAD_TIMEOUT_SECONDS = 2


def hosts_of(primary_domain: str) -> set[str]:
    """Every host name that belongs to a tenant's domain."""
    domain = primary_domain.lower().removeprefix("www.")
    return {domain, f"www.{domain}", f"api.{domain}"}


class TenantResolver:
    """Host name to tenant id, from a small map kept in memory."""

    def __init__(self, default_tenant_id: UUID) -> None:
        """Start empty; the first request loads the map."""
        self._default = default_tenant_id
        self._hosts: dict[str, UUID] = {}
        self._reload_at = 0.0
        self._lock = asyncio.Lock()

    async def resolve(self, db: Database, host: str) -> UUID:
        """The tenant of ``host`` ("academy.com:443" works too)."""
        if time.monotonic() >= self._reload_at:
            async with self._lock:
                # Another request may have loaded it while this one waited.
                if time.monotonic() >= self._reload_at:
                    await self._load(db)
        return self._hosts.get(host.split(":", 1)[0].lower(), self._default)

    async def _load(self, db: Database) -> None:
        """Read every tenant's domain; a database outage keeps the known ones."""
        try:
            async with asyncio.timeout(_LOAD_TIMEOUT_SECONDS), db.read_factory() as session:
                rows = await session.execute(
                    select(Tenant.primary_domain, Tenant.id).where(
                        Tenant.primary_domain.is_not(None)
                    )
                )
            self._hosts = {
                host: tenant_id for domain, tenant_id in rows for host in hosts_of(domain or "")
            }
            self._reload_at = time.monotonic() + _FRESH_SECONDS
        except Exception as error:  # noqa: BLE001 (the health checks must still answer)
            log.warning("tenant_domains_not_loaded", error=type(error).__name__)
            self._reload_at = time.monotonic() + _RETRY_SECONDS
