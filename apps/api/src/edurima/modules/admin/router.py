"""Admin HTTP endpoints: read the audit log (#153).

There is deliberately no endpoint that edits or deletes entries; the database
refuses such changes too.
"""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from edurima.core.db.deps import ReadSession
from edurima.modules.admin import service
from edurima.modules.auth.deps import Principal, require_role

router = APIRouter(prefix="/admin", tags=["admin"])

AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class AuditEntryOut(BaseModel):
    """One audit entry for the admin page."""

    id: UUID
    created_at: datetime
    actor_id: UUID
    actor_email: str
    action: str
    target_type: str
    target_id: UUID
    before: dict[str, Any]
    after: dict[str, Any]
    ip: str | None
    request_id: str | None


@router.get("/audit-log")
async def admin_audit_log(
    admin: AdminUser,
    session: ReadSession,
    before: Annotated[UUID | None, Query(description="Last id of the previous page")] = None,
    target_type: Literal[
        "order",
        "coupon",
        "course",
        "cohort",
        "session",
        "lead",
        "video",
        "lesson",
        "series",
        "user",
        "community_space",
        "community_post",
        "community_comment",
        "exercise",
        "homework",
        "review",
        "instructor_profile",
        "instructor_application",
        "instructor_invitation",
        "game",
        "points",
        "organisation",
        "agreement",
        "project",
        "sales",
        "launch",
        "team_inbox",
        "transfer_settings",
        "email",
    ]
    | None = None,
    target_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditEntryOut]:
    """Newest admin actions first; filter by record kind or one record."""
    entries = await service.list_entries(
        session, limit=limit, before_id=before, target_type=target_type, target_id=target_id
    )
    return [AuditEntryOut(**asdict(e)) for e in entries]
