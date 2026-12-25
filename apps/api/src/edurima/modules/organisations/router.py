"""Endpoints for the people of an organisation (#382): managers, teachers, invited people.

Managers and teachers have ordinary accounts; ``permissions`` decides what they
may do, on every request. Our admins use the same endpoints, and what they
change is in the audit log.
"""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import (
    AppSettings,
    CurrentUser,
    Principal,
    client_ip,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.organisations import classes, people, progress
from edurima.modules.organisations.permissions import (
    Access,
    class_access,
    organisation_access,
    taught_by,
)
from edurima.modules.organisations.schemas import (
    AcceptIn,
    ClassDetailOut,
    ClassIn,
    ClassProgressOut,
    ClassSummaryOut,
    CredentialsOut,
    GroupIn,
    InviteIn,
    MembersIn,
    MyClassOut,
    MyInvitationOut,
    MyOrganisationOut,
    NewAccountsIn,
    NewClassIn,
    OrganisationHomeOut,
)

router = APIRouter(tags=["organisations"])
HOUR = 3600
NO_CONTENT = status.HTTP_204_NO_CONTENT


async def _note(
    session: WriteSession,
    request: Request,
    user: CurrentUser,
    access: Access,
    action: str,
    **after: Any,
) -> None:
    """Audit what one of our admins changed. The log is kept for good, so it has no names."""
    if access.admin:
        await audit(
            session,
            request,
            user,
            action=f"organisation.{action}",
            target_type="organisation",
            target_id=access.organisation.id,
            after=after,
        )


# --- My organisations and invitations ----------------------------------------------------------
@router.get("/me/organisations")
async def my_organisations(user: CurrentUser, session: ReadSession) -> list[MyOrganisationOut]:
    """Where the caller manages or teaches."""
    return await people.my_organisations(session, user.user_id)


@router.get("/me/classes")
async def my_classes(user: CurrentUser, session: ReadSession) -> list[MyClassOut]:
    """The caller's classes with their courses, and until when they are open (#383)."""
    return await classes.my_classes(session, user.user_id)


@router.get("/me/invitations")
async def my_invitations(user: CurrentUser, session: ReadSession) -> list[MyInvitationOut]:
    """Invitations sent to the caller's own email."""
    return await people.my_invitations(session, user.user_id)


@router.post("/me/invitations/{invitation_id}/accept", status_code=NO_CONTENT)
async def accept_invitation(
    invitation_id: UUID,
    body: AcceptIn,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
) -> None:
    """Join, or let one of the caller's children join."""
    await people.accept(session, settings, user.user_id, invitation_id, body)


@router.delete("/me/invitations/{invitation_id}", status_code=NO_CONTENT)
async def decline_invitation(invitation_id: UUID, user: CurrentUser, session: WriteSession) -> None:
    """Say no."""
    await people.decline(session, user.user_id, invitation_id)


# --- The organisation --------------------------------------------------------------------------
@router.get("/organisations/{organisation_id}")
async def organisation_home(
    organisation_id: UUID, user: CurrentUser, session: ReadSession
) -> OrganisationHomeOut:
    """Agreements, classes and people; a teacher gets only their own classes."""
    return await classes.home(session, await organisation_access(session, user, organisation_id))


@router.post("/organisations/{organisation_id}/invitations", status_code=NO_CONTENT)
async def invite(
    organisation_id: UUID,
    body: InviteIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> None:
    """Invite people by email. Rate limited: every one of them gets an email."""
    access = await organisation_access(session, user, organisation_id, manage=True)
    await enforce_rate_limit(
        request, f"org-invite:{organisation_id}", limit=30, window_seconds=HOUR
    )
    await people.invite(session, settings, access, body)
    await _note(session, request, user, access, "invite", role=body.role, people=len(body.people))


@router.delete(
    "/organisations/{organisation_id}/invitations/{invitation_id}", status_code=NO_CONTENT
)
async def cancel_invitation(
    organisation_id: UUID, invitation_id: UUID, user: CurrentUser, session: WriteSession
) -> None:
    """Take an invitation back."""
    await organisation_access(session, user, organisation_id, manage=True)
    await people.cancel_invitation(session, organisation_id, invitation_id)


@router.delete("/organisations/{organisation_id}/members/{member_id}", status_code=NO_CONTENT)
async def remove_member(
    organisation_id: UUID,
    member_id: UUID,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
) -> None:
    """Take somebody out; an account the school made is erased with all its data."""
    access = await organisation_access(session, user, organisation_id, manage=True)
    await people.remove_member(session, access, member_id)
    await _note(session, request, user, access, "remove_member", member_id=str(member_id))


@router.post("/organisations/{organisation_id}/members/{member_id}/password")
async def reset_password(
    organisation_id: UUID,
    member_id: UUID,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
) -> CredentialsOut:
    """A new password for an account the school made; teachers for their own classes."""
    access = await organisation_access(session, user, organisation_id)
    limit_to = None if access.manager else await taught_by(session, user.user_id)
    await enforce_rate_limit(
        request, f"org-password:{user.user_id}", limit=100, window_seconds=HOUR
    )
    result = await people.reset_password(session, access, member_id, limit_to)
    await _note(session, request, user, access, "reset_password", member_id=str(member_id))
    return result


# --- Classes -------------------------------------------------------------------------------------
@router.post("/organisations/{organisation_id}/classes", status_code=status.HTTP_201_CREATED)
async def add_class(
    organisation_id: UUID,
    body: NewClassIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
) -> ClassDetailOut:
    """A new class in one of the agreements."""
    access = await organisation_access(session, user, organisation_id, manage=True)
    found = await classes.add_class(session, organisation_id, body.agreement_id, body)
    await _note(session, request, user, access, "add_class", name=body.name)
    return await classes.detail(session, access, found)


@router.get("/classes/{class_id}")
async def class_detail(class_id: UUID, user: CurrentUser, session: ReadSession) -> ClassDetailOut:
    """A class with its people, for its teachers and the managers."""
    return await classes.detail(session, *await class_access(session, user, class_id))


@router.put("/classes/{class_id}")
async def save_class(
    class_id: UUID, body: ClassIn, user: CurrentUser, request: Request, session: WriteSession
) -> ClassDetailOut:
    """Change the name and the courses."""
    access, found = await class_access(session, user, class_id, manage=True)
    await classes.save_class(session, found, body)
    await _note(session, request, user, access, "save_class", name=body.name)
    return await classes.detail(session, access, found)


@router.put(
    "/admin/classes/{class_id}/courses/{course_id}/group",
    status_code=NO_CONTENT,
    tags=["admin"],
)
async def set_class_group(
    class_id: UUID,
    course_id: UUID,
    body: GroupIn,
    user: Annotated[Principal, Depends(require_role("admin"))],
    request: Request,
    session: WriteSession,
) -> None:
    """Choose the private group in which we teach a live course to a class (#383); audited."""
    access, found = await class_access(session, user, class_id, manage=True)
    await classes.set_group(session, found, course_id, body.cohort_id)
    await _note(
        session,
        request,
        user,
        access,
        "set_group",
        name=found.name,
        course_id=str(course_id),
        cohort_id=str(body.cohort_id) if body.cohort_id else None,
    )


@router.delete("/classes/{class_id}", status_code=NO_CONTENT)
async def delete_class(
    class_id: UUID, user: CurrentUser, request: Request, session: WriteSession
) -> None:
    """Delete a class that has no students."""
    access, found = await class_access(session, user, class_id, manage=True)
    name = found.name
    await classes.delete_class(session, found)
    await _note(session, request, user, access, "delete_class", name=name)


@router.post("/classes/{class_id}/members", status_code=NO_CONTENT)
async def add_to_class(
    class_id: UUID, body: MembersIn, user: CurrentUser, session: WriteSession
) -> None:
    """Put people of the organisation in this class too."""
    _, found = await class_access(session, user, class_id, manage=True)
    await people.add_to_class(session, found, body.member_ids)


@router.delete("/classes/{class_id}/members/{member_id}", status_code=NO_CONTENT)
async def remove_from_class(
    class_id: UUID, member_id: UUID, user: CurrentUser, session: WriteSession
) -> None:
    """Take somebody out of this class; they stay in the organisation."""
    await class_access(session, user, class_id, manage=True)
    await people.remove_from_class(session, class_id, member_id)


@router.post("/classes/{class_id}/accounts", status_code=status.HTTP_201_CREATED)
async def add_accounts(
    class_id: UUID,
    body: NewAccountsIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> list[CredentialsOut]:
    """Accounts for students without an email. The passwords are in this answer only."""
    access, found = await class_access(session, user, class_id, manage=True)
    await enforce_rate_limit(
        request, f"org-accounts:{access.organisation.id}", limit=60, window_seconds=HOUR
    )
    made = await people.add_accounts(session, access, found, body, client_ip(request, settings))
    await _note(session, request, user, access, "add_accounts", accounts=len(made))
    return made


# --- Progress (#384) ------------------------------------------------------------------------------
def _csv(rows: list[ClassProgressOut], locale: str) -> Response:
    """The numbers as a download."""
    return Response(
        content=progress.to_csv(rows, locale),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="edurima-progress.csv"'},
    )


@router.get("/organisations/{organisation_id}/progress")
async def organisation_progress(
    organisation_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> list[ClassSummaryOut]:
    """Each class in a few numbers; a teacher gets only their own classes."""
    access = await organisation_access(session, user, organisation_id)
    class_ids = await progress.visible_classes(session, access)
    return [c.summary for c in await progress.progress_of(session, settings, class_ids)]


@router.get("/organisations/{organisation_id}/progress.csv", response_class=Response)
async def export_organisation_progress(
    organisation_id: UUID,
    user: CurrentUser,
    session: ReadSession,
    settings: AppSettings,
    locale: Literal["ar", "en"] = "ar",
) -> Response:
    """Every student of the classes the caller may see, as a CSV file."""
    access = await organisation_access(session, user, organisation_id)
    class_ids = await progress.visible_classes(session, access)
    return _csv(await progress.progress_of(session, settings, class_ids), locale)


@router.get("/classes/{class_id}/progress")
async def class_progress(
    class_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> ClassProgressOut:
    """How a class is doing, for its teachers and the managers."""
    await class_access(session, user, class_id)
    return (await progress.progress_of(session, settings, {class_id}))[0]


@router.get("/classes/{class_id}/progress.csv", response_class=Response)
async def export_class_progress(
    class_id: UUID,
    user: CurrentUser,
    session: ReadSession,
    settings: AppSettings,
    locale: Literal["ar", "en"] = "ar",
) -> Response:
    """The same class as a CSV file."""
    await class_access(session, user, class_id)
    return _csv(await progress.progress_of(session, settings, {class_id}), locale)
