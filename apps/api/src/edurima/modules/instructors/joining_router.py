"""Becoming an instructor (#476): apply or accept an invitation; admins decide and invite."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import (
    AppSettings,
    CurrentUser,
    Principal,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.instructors import joining
from edurima.modules.instructors.schemas import (
    AdminApplicationOut,
    ApplicationIn,
    ApplicationOut,
    JoiningOut,
    RejectIn,
    TeachingInvitationOut,
    TeachingInviteIn,
)

router = APIRouter(tags=["instructors"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
NO_CONTENT = status.HTTP_204_NO_CONTENT


# --- The person ---------------------------------------------------------------------------
@router.get("/me/instructor-application")
async def my_application(user: CurrentUser, session: ReadSession) -> JoiningOut:
    """Your application, your invitation, and whether your account can teach."""
    return await joining.mine(session, user.user_id)


@router.post("/me/instructor-application", status_code=status.HTTP_201_CREATED)
async def send_application(
    body: ApplicationIn, user: CurrentUser, request: Request, session: WriteSession
) -> ApplicationOut:
    """Apply to teach. An admin reads it, and the answer comes by email."""
    await enforce_rate_limit(
        request, f"instructor-apply:{user.user_id}", limit=5, window_seconds=86400
    )
    return await joining.apply(session, user.user_id, body)


@router.delete("/me/instructor-application", status_code=NO_CONTENT)
async def withdraw_application(user: CurrentUser, session: WriteSession) -> None:
    """Take back an application that still waits."""
    await joining.withdraw(session, user.user_id)


@router.post("/me/instructor-invitation/accept", status_code=NO_CONTENT)
async def accept_invitation(
    user: CurrentUser, session: WriteSession, settings: AppSettings
) -> None:
    """Accept the invitation to your address. Every session of the account ends."""
    await joining.accept(session, settings, user.user_id)


@router.delete("/me/instructor-invitation", status_code=NO_CONTENT)
async def decline_invitation(user: CurrentUser, session: WriteSession) -> None:
    """Say no to the invitation."""
    await joining.decline(session, user.user_id)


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
    """Make the applicant an instructor; they get an email. Audited."""
    user_id = await joining.approve(session, settings, application_id)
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
    if user_id is not None:
        # The same entry as on the person's page, so that their history is whole.
        await audit(
            session,
            request,
            admin,
            action="user.role",
            target_type="user",
            target_id=user_id,
            before={"role": "student"},
            after={"role": "instructor"},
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
    settings: AppSettings,
) -> None:
    """Refuse the application; the applicant gets the reason by email. Audited."""
    await joining.reject(session, settings, application_id, body.reason)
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
