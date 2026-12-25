"""Endpoints for guardians, and the admin list of young students (#373)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.auth.deps import (
    AppSettings,
    CurrentUser,
    Principal,
    client_ip,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.auth.schemas import StatusOut
from edurima.modules.family import handover, places, service
from edurima.modules.family.schemas import (
    AdminYoungStudentOut,
    BirthDateIn,
    ChildDeleteIn,
    ChildIn,
    ChildOut,
    ChildPasswordIn,
    ChildPatch,
    ConsentIn,
    HandoverIn,
    HandoverOut,
    RulesOut,
)

router = APIRouter(tags=["family"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
HOUR = 3600


def _asker(user: Principal, request: Request, settings: AppSettings) -> service.Asker:
    """The guardian and their address, for the consent record."""
    return service.Asker(user.user_id, client_ip(request, settings))


@router.get("/family/rules")
async def family_rules(settings: AppSettings) -> RulesOut:
    """Ages and the consent text in force (public: sign-up shows them)."""
    return RulesOut(
        consent_age=settings.guardian_consent_age,
        youngest=service.YOUNGEST,
        oldest=service.OLDEST,
        consent_version=service.CONSENT_VERSION,
    )


@router.put("/me/birth-date", status_code=status.HTTP_204_NO_CONTENT)
async def set_my_birth_date(
    body: BirthDateIn, user: CurrentUser, session: WriteSession, settings: AppSettings
) -> None:
    """A student with their own account tells their age, before a course for ages 9 to 17."""
    await places.set_own_birth_date(session, settings, user.user_id, body.birth_date)


@router.get("/me/handover")
async def my_handover(user: CurrentUser, session: ReadSession) -> HandoverOut:
    """Whether the caller is 18 and still uses a guardian's or a school's account (#412)."""
    return HandoverOut(available=await handover.is_available(session, user.user_id))


@router.post("/me/handover", status_code=status.HTTP_202_ACCEPTED)
async def request_handover(
    body: HandoverIn, user: CurrentUser, request: Request, session: WriteSession
) -> StatusOut:
    """Email a link to the student's own address. The answer never says if it has an account."""
    email = str(body.email).lower()
    # Few tries: the password is checked here, and somebody else's inbox gets the email.
    await enforce_rate_limit(request, f"handover:user:{user.user_id}", limit=5, window_seconds=HOUR)
    await enforce_rate_limit(request, f"handover:email:{email}", limit=3, window_seconds=HOUR)
    await handover.request(session, user.user_id, email=email, password=body.password)
    return StatusOut(status="accepted")


@router.get("/family/children")
async def my_children(user: CurrentUser, session: ReadSession) -> list[ChildOut]:
    """The caller's own children."""
    return await service.list_children(session, user.user_id)


@router.post("/family/children", status_code=status.HTTP_201_CREATED)
async def add_child(
    body: ChildIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> ChildOut:
    """Create a child's account. Rate limited: the answer says if a username is taken."""
    await enforce_rate_limit(
        request, f"family-add:user:{user.user_id}", limit=20, window_seconds=HOUR
    )
    return await service.add_child(session, settings, _asker(user, request, settings), body)


@router.patch("/family/children/{child_id}")
async def change_child(
    child_id: UUID,
    body: ChildPatch,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
) -> ChildOut:
    """Correct the child's name or birth date."""
    sent = body.model_dump(exclude_unset=True)
    return await service.change_child(
        session,
        settings,
        user.user_id,
        child_id,
        full_name=sent.get("full_name"),
        birth_date=sent.get("birth_date"),
    )


@router.put("/family/children/{child_id}/password", status_code=status.HTTP_204_NO_CONTENT)
async def set_child_password(
    child_id: UUID,
    body: ChildPasswordIn,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
) -> None:
    """Give the child a new password (for a forgotten one)."""
    await service.set_child_password(session, settings, user.user_id, child_id, body.new_password)


@router.put("/family/children/{child_id}/consent")
async def give_consent(
    child_id: UUID,
    body: ConsentIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> ChildOut:
    """The guardian agrees to the text in force."""
    asker = _asker(user, request, settings)
    return await service.give_consent(session, settings, asker, child_id, body)


@router.delete("/family/children/{child_id}/consent")
async def withdraw_consent(
    child_id: UUID,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> ChildOut:
    """The guardian takes it back: the child can't log in any more."""
    asker = _asker(user, request, settings)
    return await service.withdraw_consent(session, settings, asker, child_id)


@router.get("/family/children/{child_id}/export")
async def export_child(
    child_id: UUID, user: CurrentUser, request: Request, session: ReadSession
) -> dict[str, Any]:
    """Download everything we hold about the child, as a file."""
    await enforce_rate_limit(request, f"export:user:{user.user_id}", limit=5, window_seconds=HOUR)
    data = await service.export_child(session, user.user_id, child_id)
    return JSONResponse(  # type: ignore[return-value]
        data,
        headers={
            "Content-Disposition": 'attachment; filename="edurima-child-data.json"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/family/children/{child_id}/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_child(
    child_id: UUID,
    body: ChildDeleteIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
) -> None:
    """Erase the child's account and data, with the guardian's own password."""
    await enforce_rate_limit(
        request, f"account-delete:user:{user.user_id}", limit=5, window_seconds=900
    )
    await service.delete_child(session, user.user_id, child_id, body.password)


@router.get("/admin/young-students")
async def admin_young_students(
    _: AdminUser,
    session: ReadSession,
    before: Annotated[UUID | None, Query(description="Last id of the previous page")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AdminYoungStudentOut]:
    """Young students, newest first, with their guardian and the agreement in force."""
    return await service.list_young(session, limit=limit, before_id=before)
