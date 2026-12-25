"""Background work of ``family``: students who turn 18 (#412)."""

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.registry import periodic_task
from edurima.modules.family.handover import handle_birthdays


@periodic_task("family.handle_birthdays", every_seconds=3600)
async def birthdays(session: AsyncSession) -> int:
    """Tell guardians, once, that the student is an adult now."""
    return await handle_birthdays(session, get_settings())
