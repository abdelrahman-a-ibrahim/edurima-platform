"""The team's morning email: everything that waits for an admin (#464)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.billing import cancellations, refund_requests
from edurima.modules.billing import service as billing
from edurima.modules.community import moderation
from edurima.modules.instructors import joining
from edurima.modules.instructors import service as instructors
from edurima.modules.leads import service as leads
from edurima.modules.notifications import sent
from edurima.modules.notifications.team import get_inbox
from edurima.modules.reviews import service as reviews

EMAIL_JOB = "notifications.send_team_digest"
# The team works in Cairo. After noon it is too late for a morning email: a
# worker that was down until then waits for tomorrow.
ZONE = ZoneInfo("Africa/Cairo")
FROM_HOUR, TO_HOUR = 9, 12
# How long an expired order with a transfer reference is worth mentioning.
LATE_DAYS = 7
# Emails that failed since the last morning email (#488).
FAILED_WITHIN = timedelta(days=1)


async def waiting(session: AsyncSession) -> dict[str, int]:
    """What waits, by kind; only kinds with something in them."""
    payments, late = await billing.count_waiting(session, late_days=LATE_DAYS)
    counts = {
        "payments": payments,
        "late_payments": late,
        "refund_requests": await refund_requests.count_open(session),
        "refunds": len(await cancellations.list_to_return(session)),
        "requests": await leads.count_new(session),
        "reviews": await reviews.count_waiting(session),
        "applications": await joining.count_waiting(session),
        "profiles": await instructors.count_waiting(session),
        "reports": len(await moderation.queue(session)),
        # Only new ones: an address that doesn't work isn't news every morning.
        "failed_emails": await sent.count_failed(session, datetime.now(ZONE) - FAILED_WITHIN),
    }
    return {kind: n for kind, n in counts.items() if n}


async def queue_digest(session: AsyncSession, now: datetime | None = None) -> int:
    """Queue the email once in the morning; returns 1 when there is something to say."""
    now = (now or datetime.now(ZONE)).astimezone(ZONE)
    if not FROM_HOUR <= now.hour < TO_HOUR or await get_inbox(session) is None:
        return 0
    counts = await waiting(session)
    if not counts:
        return 0
    await enqueue_job(
        session,
        EMAIL_JOB,
        {"counts": counts},
        tenant_id=current_tenant(),
        # The task runs often, on every worker; the day in the key makes it one email.
        dedupe_key=f"team-digest:{current_tenant()}:{now.date().isoformat()}",
    )
    return 1
