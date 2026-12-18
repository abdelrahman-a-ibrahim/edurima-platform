"""Background work of ``auth``: retention of sign-in records (#159)."""

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.registry import periodic_task
from edurima.modules.auth.service import purge_old_auth_records


@periodic_task("auth.purge_old_records", every_seconds=3600)
async def purge_old_records(session: AsyncSession) -> int:
    """Delete ended sign-in records and used-up one-time tokens past retention."""
    return await purge_old_auth_records(session, get_settings())
