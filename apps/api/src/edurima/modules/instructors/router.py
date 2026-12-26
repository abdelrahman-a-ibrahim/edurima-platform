"""Instructor profiles (#466): visitors read, instructors write, admins publish."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import NotFoundError
from edurima.core.storage import Storage
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, Principal, enforce_rate_limit, require_role
from edurima.modules.instructors import photos, service
from edurima.modules.instructors.schemas import (
    AdminProfileOut,
    InstructorCardOut,
    InstructorOut,
    MyProfileOut,
    PhotoIn,
    PhotoUploadOut,
    ProfileText,
    PublishIn,
)

router = APIRouter(tags=["instructors"])
Instructor = Annotated[Principal, Depends(require_role("instructor"))]
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


# --- Visitors ---------------------------------------------------------------------------
@router.get("/catalog/instructors")
async def list_instructors(
    session: ReadSession, storage: Storage, settings: AppSettings
) -> list[InstructorCardOut]:
    """Everybody with a published profile. Public."""
    return await service.list_public(session, storage, settings)


@router.get("/catalog/instructors/{slug}")
async def get_instructor(
    slug: str, session: ReadSession, storage: Storage, settings: AppSettings
) -> InstructorOut:
    """One instructor and the groups they teach now. Public."""
    return await service.get_public(session, storage, settings, slug)


@router.get("/catalog/cohorts/{slug}/instructors")
async def group_instructors(
    slug: str, session: ReadSession, storage: Storage, settings: AppSettings
) -> list[InstructorCardOut]:
    """Who teaches this group, as far as their profile is published. Public."""
    return await service.of_group(session, storage, settings, slug)


# --- The instructor ---------------------------------------------------------------------
@router.get("/instructor/profile")
async def my_profile(
    user: Instructor, session: ReadSession, storage: Storage, settings: AppSettings
) -> MyProfileOut:
    """Your own profile; 404 until you write one."""
    row = await service.own(session, user.user_id)
    if row is None:
        raise NotFoundError("No profile yet.")
    return service.mine(row, storage, settings)


@router.put("/instructor/profile")
async def write_profile(
    body: ProfileText,
    user: Instructor,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> MyProfileOut:
    """Write your profile; it shows once an admin has published it."""
    return service.mine(await service.write(session, user.user_id, body), storage, settings)


@router.delete("/instructor/profile/published")
async def hide_my_profile(
    user: Instructor, session: WriteSession, storage: Storage, settings: AppSettings
) -> MyProfileOut:
    """Hide your profile from visitors at once. What you wrote stays."""
    row = await service.own_or_404(session, user.user_id)
    await service.take_down(session, row)
    return service.mine(row, storage, settings)


@router.post("/instructor/profile/photo", status_code=status.HTTP_201_CREATED)
async def start_photo(
    body: PhotoIn,
    user: Instructor,
    request: Request,
    session: WriteSession,
    storage: Storage,
    settings: AppSettings,
) -> PhotoUploadOut:
    """Ask where to upload a new photo."""
    await enforce_rate_limit(
        request, f"instructor-photo:{user.user_id}", limit=20, window_seconds=3600
    )
    row = await service.own_or_404(session, user.user_id)
    ticket = await photos.start(
        session, storage, settings, row, content_type=body.content_type, size=body.size
    )
    return PhotoUploadOut(url=ticket.url, headers=ticket.headers, expires_at=ticket.expires_at)


@router.post("/instructor/profile/photo/uploaded")
async def photo_uploaded(
    user: Instructor, session: WriteSession, storage: Storage, settings: AppSettings
) -> MyProfileOut:
    """The file has arrived: check it."""
    row = await service.own_or_404(session, user.user_id)
    await photos.uploaded(session, storage, settings, row)
    return service.mine(row, storage, settings)


@router.delete("/instructor/profile/photo")
async def remove_photo(
    user: Instructor, session: WriteSession, storage: Storage, settings: AppSettings
) -> MyProfileOut:
    """Take the photo out of what you wrote; visitors see it until the next publication."""
    row = await service.own_or_404(session, user.user_id)
    if row.photo_id is not None:
        await photos.drop_draft(session, row)
        row.waiting = True
    return service.mine(row, storage, settings)


# --- Admins -----------------------------------------------------------------------------
@router.get("/admin/instructor-profiles", tags=["admin"])
async def admin_profiles(
    _: AdminUser, session: ReadSession, storage: Storage, settings: AppSettings
) -> list[AdminProfileOut]:
    """Every profile, those that wait first. Admin only."""
    return await service.list_for_admin(session, storage, settings)


@router.post(
    "/admin/instructor-profiles/{profile_id}/publish",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["admin"],
)
async def publish_profile(
    profile_id: UUID, body: PublishIn, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Show the version the admin read; audited."""
    row = await service.get_locked(session, profile_id)
    before = row.published is not None
    await service.publish(session, row, body.seen)
    await audit(
        session,
        request,
        admin,
        action="instructor_profile.publish",
        target_type="instructor_profile",
        target_id=profile_id,
        # No text: the log outlives the account.
        before={"published": before},
        after={"published": True},
    )


@router.post(
    "/admin/instructor-profiles/{profile_id}/take-down",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["admin"],
)
async def take_profile_down(
    profile_id: UUID, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Hide a profile from visitors at once, or refuse one that waits; audited."""
    row = await service.get_locked(session, profile_id)
    before = await service.take_down(session, row)
    await audit(
        session,
        request,
        admin,
        action="instructor_profile.take_down",
        target_type="instructor_profile",
        target_id=profile_id,
        before={"published": before},
        after={"published": False},
    )
