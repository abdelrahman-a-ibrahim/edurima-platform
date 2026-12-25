"""Endpoints of ``protection`` (#169): the apps report, an admin reviews."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import NotFoundError
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import CurrentUser, Principal, require_role
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.protection import service

router = APIRouter(tags=["protection"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class CaptureIn(BaseModel):
    """What the app noticed."""

    kind: Literal["screenshot", "recording"]
    platform: Literal["ios", "android", "windows", "macos"]
    content_type: Literal["lesson", "lecture"]
    content_id: UUID


class CaptureOut(BaseModel):
    """What the app should tell the student."""

    # "warn": explain the rule. "review": say that the team will look at the account.
    action: Literal["warn", "review"]


class FlaggedAccountOut(BaseModel):
    """An account that awaits a review."""

    user_id: UUID
    name: str
    email: str
    attempts: int
    first_at: datetime
    last_at: datetime
    platforms: list[str]


@router.post("/me/capture-events", status_code=status.HTTP_202_ACCEPTED)
async def report_capture(body: CaptureIn, user: CurrentUser, session: WriteSession) -> CaptureOut:
    """Our apps call this when the student records or photographs the screen.

    People can only report themselves, so nobody can frame another account.
    """
    flagged = await service.report(session, user.user_id, body.model_dump())
    return CaptureOut(action="review" if flagged else "warn")


@router.get("/admin/capture-reviews")
async def admin_capture_reviews(_: AdminUser, session: ReadSession) -> list[FlaggedAccountOut]:
    """Accounts with repeated attempts, the latest first."""
    rows = await service.list_flagged(session)
    people = await get_user_contacts(session, {row.user_id for row in rows})
    return [
        FlaggedAccountOut(
            user_id=row.user_id,
            name=people[row.user_id].full_name,
            email=people[row.user_id].email,
            attempts=row.attempts,
            first_at=row.first_at,
            last_at=row.last_at,
            platforms=row.platforms,
        )
        for row in rows
        if row.user_id in people
    ]


@router.post("/admin/capture-reviews/{user_id}/done", status_code=status.HTTP_204_NO_CONTENT)
async def admin_capture_reviewed(
    user_id: UUID, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Take an account off the list; new attempts start counting from zero. Audited."""
    attempts = await service.mark_reviewed(session, user_id)
    if not attempts:
        raise NotFoundError()
    await audit(
        session,
        request,
        admin,
        action="capture.review",
        target_type="user",
        target_id=user_id,
        after={"attempts": attempts},
    )
