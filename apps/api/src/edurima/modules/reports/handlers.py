"""Background work of ``reports``: the weekly email (#378), the team's morning email (#464)."""

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler, periodic_task
from edurima.modules.reports import team, weekly


@periodic_task("reports.queue_weekly_emails", every_seconds=300)
async def queue_weekly_emails(session: AsyncSession) -> int:
    """On Saturday, queue one email for each guardian with children."""
    return await weekly.queue_due(session)


@job_handler(weekly.EMAIL_JOB)
async def weekly_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Collect one guardian's week and queue the email."""
    await weekly.email_guardian(
        ctx.session,
        get_settings(),
        UUID(payload["guardian_id"]),
        date.fromisoformat(payload["week"]),
    )


@periodic_task("reports.queue_team_digest", every_seconds=900)
async def queue_team_digest(session: AsyncSession) -> int:
    """Each morning, tell the team what waits for them."""
    return await team.queue_digest(session)
