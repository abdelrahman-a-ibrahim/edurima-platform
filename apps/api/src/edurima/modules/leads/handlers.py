"""Background work of ``leads``: retention (#32)."""

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.registry import periodic_task
from edurima.modules.leads.service import purge_old


@periodic_task("leads.purge_old", every_seconds=3600)
async def purge_old_leads(session: AsyncSession) -> int:
    """Delete requests past their retention."""
    return await purge_old(session, get_settings())
