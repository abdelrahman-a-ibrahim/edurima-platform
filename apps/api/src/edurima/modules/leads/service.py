"""Business rules of requests from companies, schools and universities (#32, #380)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.outbox import publish_event
from edurima.core.tenancy import current_tenant
from edurima.modules.leads.models import Lead
from edurima.modules.leads.schemas import LeadIn

log = get_logger(__name__)

RECEIVED = "leads.received"


async def receive(session: AsyncSession, body: LeadIn) -> None:
    """Store a request and tell the team by email.

    A filled trap field means a bot: nothing is stored, and the bot gets the
    same answer as everyone so it does not learn why.
    """
    if body.website:
        log.info("lead_trap_triggered")
        return
    lead = Lead(tenant_id=current_tenant(), **body.model_dump(exclude={"website"}))
    session.add(lead)
    await session.flush()
    # Same transaction: the email goes out only if the request is saved.
    await publish_event(
        session,
        RECEIVED,
        {
            "lead_id": str(lead.id),
            **body.model_dump(exclude={"website", "locale"}),
            "lead_locale": lead.locale,
        },
    )
    log.info("lead_received", lead_id=str(lead.id), kind=lead.kind)


async def list_leads(
    session: AsyncSession,
    *,
    status: str,
    limit: int,
    before_id: UUID | None = None,
    source: str | None = None,
) -> list[Lead]:
    """Requests in one status, newest first; ``before_id`` continues a page.

    ``source`` keeps only the ones from "organisations", or only "questions".
    """
    query = select(Lead).where(Lead.tenant_id == current_tenant(), Lead.status == status)
    if source is not None:
        asks = Lead.kind == "question"
        query = query.where(asks if source == "questions" else ~asks)
    if before_id is not None:
        query = query.where(Lead.id < before_id)
    return list(await session.scalars(query.order_by(Lead.id.desc()).limit(limit)))


async def count_new(session: AsyncSession) -> int:
    """How many requests and questions nobody has looked at yet."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(Lead)
            .where(Lead.tenant_id == current_tenant(), Lead.status == "new")
        )
        or 0
    )


async def get_lead(session: AsyncSession, lead_id: UUID) -> Lead:
    """One request, locked for a change.

    Raises:
        NotFoundError: No such request in this tenant.
    """
    lead = await session.scalar(
        select(Lead).where(Lead.tenant_id == current_tenant(), Lead.id == lead_id).with_for_update()
    )
    if lead is None:
        raise NotFoundError()
    return lead


async def purge_old(session: AsyncSession, settings: Settings) -> int:
    """Delete requests older than ``RETENTION_LEADS_DAYS``."""
    cutoff = datetime.now(UTC) - timedelta(days=settings.retention_leads_days)
    ids = await session.scalars(delete(Lead).where(Lead.created_at < cutoff).returning(Lead.id))
    return len(list(ids))
