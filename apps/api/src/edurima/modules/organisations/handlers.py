"""Background work of ``organisations`` (#382)."""

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.registry import periodic_task
from edurima.modules.organisations.people import purge_invitations


@periodic_task("organisations.purge_invitations", every_seconds=3600)
async def purge_old_invitations(session: AsyncSession) -> int:
    """Delete invitations that expired without an answer."""
    return await purge_invitations(session)
