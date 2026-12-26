"""Personal data held by ``instructors`` (#159): the profile, the application, the invitation."""

from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import get_accounts
from edurima.modules.instructors import photos, service
from edurima.modules.instructors.models import InstructorApplication, InstructorInvitation

FIELDS = ("slug", "draft", "photo_status", "waiting", "published", "published_at")


@personal_data_exporter("instructor_profile")
async def export_profile(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """What they wrote and what visitors see."""
    row = await service.own(session, user_id)
    return rows_to_json([row], FIELDS) if row else []


@personal_data_eraser("instructor_profile")
async def erase_profile(session: AsyncSession, user_id: UUID) -> None:
    """Delete the profile and every photo."""
    row = await service.own(session, user_id, lock=True)
    if row is not None:
        await photos.delete_files(session, photos.folder(row))
        await session.delete(row)


async def _joining(
    session: AsyncSession, user_id: UUID
) -> tuple[list[InstructorApplication], list[InstructorInvitation]]:
    """Applications and invitations of their confirmed address (#476, #482)."""
    account = (await get_accounts(session, {user_id})).get(user_id)
    # Before it is confirmed, the address may be somebody else's.
    email = account.email if account and account.email_verified_at else None
    applications = await session.scalars(
        select(InstructorApplication).where(
            InstructorApplication.tenant_id == current_tenant(),
            InstructorApplication.email == email,
        )
    )
    invitations = await session.scalars(
        select(InstructorInvitation).where(
            InstructorInvitation.tenant_id == current_tenant(),
            or_(InstructorInvitation.user_id == user_id, InstructorInvitation.email == email),
        )
    )
    return list(applications), list(invitations)


@personal_data_exporter("instructor_application")
async def export_application(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """What they told us when they applied to teach, and the answer."""
    fields = (
        "created_at",
        "full_name",
        "email",
        "topic",
        "about",
        "link",
        "status",
        "reason",
        "decided_at",
    )
    return rows_to_json((await _joining(session, user_id))[0], fields)


@personal_data_exporter("instructor_invitation")
async def export_invitation(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Invitations to teach."""
    fields = ("created_at", "email", "expires_at", "accepted_at")
    return rows_to_json((await _joining(session, user_id))[1], fields)


@personal_data_eraser("instructor_application")
async def erase_joining(session: AsyncSession, user_id: UUID) -> None:
    """Delete the application and the invitations."""
    applications, invitations = await _joining(session, user_id)
    for row in (*applications, *invitations):
        await session.delete(row)
