"""Admin panel: emails that failed, and sending them again (#488)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.notifications import sent

router = APIRouter(prefix="/admin/emails", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class SentEmailOut(BaseModel):
    """One email: what kind and what became of it, never what it said."""

    id: UUID
    kind: str
    recipient: str | None
    state: sent.EmailState
    created_at: datetime
    at: datetime
    can_retry: bool


class RetryEmailsIn(BaseModel):
    """Failed emails to send again."""

    ids: Annotated[set[UUID], Field(min_length=1, max_length=100)]


class RetryEmailsOut(BaseModel):
    """How many go out again; the others were sent meanwhile, or it is too late."""

    count: int


@router.get("/failed")
async def failed_emails(
    _: AdminUser, session: ReadSession, limit: Annotated[int, Query(ge=1, le=100)] = 100
) -> list[SentEmailOut]:
    """Emails that failed after every try, newest first."""
    found = await sent.list_failed(session, limit=limit)
    return [SentEmailOut.model_validate(x, from_attributes=True) for x in found]


@router.post("/retry")
async def retry_emails(
    body: RetryEmailsIn, admin: AdminUser, request: Request, session: WriteSession
) -> RetryEmailsOut:
    """Send failed emails again. Each one is audited, without its address."""
    again = await sent.retry(session, body.ids)
    for email in again:
        await audit(
            session,
            request,
            admin,
            action="email.retry",
            target_type="email",
            target_id=email.id,
            after={"kind": email.kind},
        )
    return RetryEmailsOut(count=len(again))
