"""The team's inbox (#474): an admin sets it, and every email to the team asks for it.

Read for each email, so a change counts from the next one on, without a restart.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.notifications.models import TeamInbox

# What the emails are written in while no inbox is set.
DEFAULT_LOCALE = "ar"


async def get_inbox(session: AsyncSession) -> TeamInbox | None:
    """The current tenant's inbox, or None while nobody set one."""
    found: TeamInbox | None = await session.scalar(
        select(TeamInbox).where(TeamInbox.tenant_id == current_tenant())
    )
    return found


async def get_locale(session: AsyncSession) -> str:
    """The language the team reads."""
    inbox = await get_inbox(session)
    return inbox.locale if inbox else DEFAULT_LOCALE


async def set_inbox(session: AsyncSession, *, email: str, locale: str) -> TeamInbox:
    """Set or replace the inbox and send it a first email, so a typing mistake shows."""
    inbox = await get_inbox(session)
    if inbox is None:
        inbox = TeamInbox(tenant_id=current_tenant(), email=email, locale=locale)
        session.add(inbox)
    inbox.email, inbox.locale = email, locale
    await session.flush()
    await enqueue_job(
        session,
        "notifications.send_team_inbox_set",
        {"email": email, "locale": locale},
        tenant_id=current_tenant(),
    )
    return inbox


async def remove_inbox(session: AsyncSession) -> TeamInbox | None:
    """Stop the team's emails; returns what was set."""
    inbox = await get_inbox(session)
    if inbox is not None:
        await session.delete(inbox)
    return inbox
