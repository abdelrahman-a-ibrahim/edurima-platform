"""Background work of ``protection``: retention (#169)."""

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.registry import periodic_task
from edurima.modules.protection.service import purge_old


@periodic_task("protection.purge_old", every_seconds=3600)
async def purge_old_captures(session: AsyncSession) -> int:
    """Delete capture attempts past their retention."""
    return await purge_old(session, get_settings())
