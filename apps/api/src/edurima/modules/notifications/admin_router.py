"""Admin panel, Settings: where the team's emails go (#474)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, EmailStr, Field

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import Principal, enforce_rate_limit, require_role
from edurima.modules.notifications import team

router = APIRouter(prefix="/admin/team-inbox", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class TeamInboxIn(BaseModel):
    """The address and the language of the emails."""

    email: Annotated[EmailStr, Field(max_length=254)]
    locale: Literal["en", "ar"]


class TeamInboxOut(BaseModel):
    """What is set; ``email`` is null while nobody set it."""

    email: str | None
    locale: str


@router.get("")
async def read_team_inbox(_: AdminUser, session: ReadSession) -> TeamInboxOut:
    """Where the team's emails go now."""
    inbox = await team.get_inbox(session)
    if inbox is None:
        return TeamInboxOut(email=None, locale=team.DEFAULT_LOCALE)
    return TeamInboxOut(email=inbox.email, locale=inbox.locale)


@router.put("")
async def set_team_inbox(
    body: TeamInboxIn, admin: AdminUser, request: Request, session: WriteSession
) -> TeamInboxOut:
    """Set or change it; the new address gets an email at once. A change is audited."""
    # Every save sends an email to whatever address was typed.
    await enforce_rate_limit(
        request, f"team-inbox:user:{admin.user_id}", limit=10, window_seconds=3600
    )
    old = await team.get_inbox(session)
    before = {"email": old.email, "locale": old.locale} if old else None
    after = {"email": str(body.email).lower(), "locale": body.locale}
    inbox = await team.set_inbox(session, **after)
    # Saving the same again only repeats the test email.
    if before != after:
        await audit(
            session,
            request,
            admin,
            action="team_inbox.set",
            target_type="team_inbox",
            target_id=inbox.id,
            before=before,
            after=after,
        )
    return TeamInboxOut(**after)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def remove_team_inbox(admin: AdminUser, request: Request, session: WriteSession) -> Response:
    """Stop the team's emails; everything still shows in the admin panel. Audited."""
    old = await team.remove_inbox(session)
    if old is not None:
        await audit(
            session,
            request,
            admin,
            action="team_inbox.remove",
            target_type="team_inbox",
            target_id=old.id,
            before={"email": old.email, "locale": old.locale},
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
