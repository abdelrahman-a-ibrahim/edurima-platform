"""HTTP endpoints of ``leads``: the public form, and the admin list (#32)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import (
    AppSettings,
    Principal,
    client_ip,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.leads import service
from edurima.modules.leads.models import Lead
from edurima.modules.leads.schemas import (
    LeadIn,
    LeadOut,
    LeadPatch,
    LeadReceivedOut,
    LeadSource,
    LeadStatus,
)

router = APIRouter(tags=["leads"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


def _out(lead: Lead) -> LeadOut:
    """One row for the admin page."""
    return LeadOut.model_validate(lead, from_attributes=True)


@router.post("/leads", status_code=status.HTTP_202_ACCEPTED)
async def send_request(
    body: LeadIn, request: Request, session: WriteSession, settings: AppSettings
) -> LeadReceivedOut:
    """Ask for one of our services for organisations, or a question from the help page (public)."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"lead:ip:{ip}", limit=5, window_seconds=3600)
    await service.receive(session, body)
    return LeadReceivedOut()


@router.get("/admin/leads")
async def admin_leads(
    _: AdminUser,
    session: ReadSession,
    lead_status: Annotated[LeadStatus, Query(alias="status")] = "new",
    source: LeadSource | None = None,
    before: Annotated[UUID | None, Query(description="Last id of the previous page")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[LeadOut]:
    """Requests in one status, newest first."""
    leads = await service.list_leads(
        session, status=lead_status, limit=limit, before_id=before, source=source
    )
    return [_out(lead) for lead in leads]


@router.patch("/admin/leads/{lead_id}")
async def admin_update_lead(
    lead_id: UUID, body: LeadPatch, admin: AdminUser, request: Request, session: WriteSession
) -> LeadOut:
    """Move a request to another status; audited."""
    lead = await service.get_lead(session, lead_id)
    old = lead.status
    if old != body.status:
        lead.status = body.status
        await session.flush()
        await audit(
            session,
            request,
            admin,
            action="lead.update",
            target_type="lead",
            target_id=lead.id,
            before={"status": old},
            after={"status": lead.status},
        )
    return _out(lead)
