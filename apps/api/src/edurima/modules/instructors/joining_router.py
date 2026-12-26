"""Becoming an instructor (#476, #482): visitors apply, admins decide and invite, links open."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import (
    AppSettings,
    Principal,
    client_ip,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.instructors import joining
from edurima.modules.instructors.schemas import (
    AcceptInvitationIn,
    AdminApplicationOut,
    ApplicationIn,
    ApplicationReceivedOut,
    InvitationTokenIn,
    OpenInvitationOut,
    RejectIn,
    TeachingInvitationOut,
    TeachingInviteIn,
)

router = APIRouter(tags=["instructors"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
NO_CONTENT = status.HTTP_204_NO_CONTENT


# --- Visitors -------------------------------------------------------------------------------
@router.post("/instructor-applications", status_code=status.HTTP_202_ACCEPTED)
async def send_application(
    body: ApplicationIn, request: Request, session: WriteSession, settings: AppSettings
) -> ApplicationReceivedOut:
    """Apply to teach (public, no account). An admin reads it; the answer comes by email."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"instructor-apply:ip:{ip}", limit=5, window_seconds=3600)
    await joining.apply(session, body)
    return ApplicationReceivedOut()


@router.post("/instructor-invitations/open")
async def open_invitation(
    body: InvitationTokenIn, request: Request, session: ReadSession, settings: AppSettings
) -> OpenInvitationOut:
    """What the link in the email is for (public; the token is the proof)."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"instructor-open:ip:{ip}", limit=30, window_seconds=60)
    return await joining.open_invitation(session, body.token)


@router.post("/instructor-invitations/accept", status_code=NO_CONTENT)
async def accept_invitation(
    body: AcceptInvitationIn, request: Request, session: WriteSession, settings: AppSettings
) -> None:
    """Open the instructor's account (public; the token is the proof, and works once)."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(request, f"instructor-accept:ip:{ip}", limit=10, window_seconds=60)
    await joining.accept(session, settings, body, ip)


# --- Admins: applications -----------------------------------------------------------------
@router.get("/admin/instructor-applications", tags=["admin"])
async def admin_applications(_: AdminUser, session: ReadSession) -> list[AdminApplicationOut]:
    """Applications to teach, those that wait first. Admin only."""
    return await joining.list_applications(session)


@router.post(
    "/admin/instructor-applications/{application_id}/approve",
    status_code=NO_CONTENT,
    tags=["admin"],
)
async def approve_application(
    application_id: UUID,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> None:
    """Congratulate the applicant and send the link that opens their account. Audited."""
    await joining.approve(session, settings, application_id)
    await audit(
        session,
        request,
        admin,
        action="instructor_application.approve",
        target_type="instructor_application",
        target_id=application_id,
        before={"status": "waiting"},
        after={"status": "approved"},
    )


@router.post(
    "/admin/instructor-applications/{application_id}/reject",
    status_code=NO_CONTENT,
    tags=["admin"],
)
async def reject_application(
    application_id: UUID,
    body: RejectIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
) -> None:
    """Refuse the application; the applicant gets the reason by email. Audited."""
    await joining.reject(session, application_id, body.reason)
    await audit(
        session,
        request,
        admin,
        action="instructor_application.reject",
        target_type="instructor_application",
        target_id=application_id,
        # Not the reason: the log outlives the account.
        before={"status": "waiting"},
        after={"status": "rejected"},
    )


# --- Admins: invitations ------------------------------------------------------------------
@router.get("/admin/instructor-invitations", tags=["admin"])
async def admin_invitations(_: AdminUser, session: ReadSession) -> list[TeachingInvitationOut]:
    """Open invitations, then accepted ones. Admin only."""
    return await joining.list_invitations(session)


@router.post("/admin/instructor-invitations", status_code=status.HTTP_201_CREATED, tags=["admin"])
async def send_invitation(
    body: TeachingInviteIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> TeachingInvitationOut:
    """Invite an address to teach, or send its invitation again. Audited."""
    await enforce_rate_limit(
        request, f"instructor-invite:{admin.user_id}", limit=30, window_seconds=3600
    )
    invitation = await joining.invite(session, settings, body.email, body.locale)
    await audit(
        session,
        request,
        admin,
        action="instructor_invitation.send",
        target_type="instructor_invitation",
        target_id=invitation.id,
        after={"expires_at": invitation.expires_at.isoformat()},
    )
    return invitation


@router.delete(
    "/admin/instructor-invitations/{invitation_id}", status_code=NO_CONTENT, tags=["admin"]
)
async def cancel_invitation(
    invitation_id: UUID, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Take an invitation back. Audited."""
    if await joining.cancel_invitation(session, invitation_id):
        await audit(
            session,
            request,
            admin,
            action="instructor_invitation.cancel",
            target_type="instructor_invitation",
            target_id=invitation_id,
        )
