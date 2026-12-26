"""Rules of instructor profiles (#466): who writes, what shows, and what admins may do.

The instructor writes; visitors see the copy an admin published. Taking a profile
down works at once, for both of them. A profile also disappears with the account:
suspended, or no longer an instructor.
"""

import re
import secrets
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts import service as cohorts
from edurima.modules.instructors import photos
from edurima.modules.instructors.models import InstructorProfile
from edurima.modules.instructors.schemas import (
    AdminProfileOut,
    InstructorCardOut,
    InstructorOut,
    MyProfileOut,
    ProfileText,
    TaughtOut,
)
from edurima.modules.media import service as media


# --- Reading rows -----------------------------------------------------------------------
async def own(
    session: AsyncSession, user_id: UUID, *, lock: bool = False
) -> InstructorProfile | None:
    """The caller's profile, if they wrote one."""
    query = select(InstructorProfile).where(
        InstructorProfile.tenant_id == current_tenant(), InstructorProfile.user_id == user_id
    )
    return await session.scalar(query.with_for_update() if lock else query)


async def own_or_404(session: AsyncSession, user_id: UUID) -> InstructorProfile:
    """The caller's profile, locked.

    Raises:
        NotFoundError: Not written yet.
    """
    row = await own(session, user_id, lock=True)
    if row is None:
        raise NotFoundError("Write the profile first.")
    return row


async def _shown(
    session: AsyncSession, *, slug: str | None = None, user_ids: list[UUID] | None = None
) -> list[InstructorProfile]:
    """Published profiles of people who teach today, the oldest first."""
    query = select(InstructorProfile).where(
        InstructorProfile.tenant_id == current_tenant(), InstructorProfile.published.is_not(None)
    )
    if slug is not None:
        query = query.where(InstructorProfile.slug == slug)
    if user_ids is not None:
        query = query.where(InstructorProfile.user_id.in_(user_ids))
    rows = list(await session.scalars(query.order_by(InstructorProfile.id)))
    accounts = await managed.get_accounts(session, {row.user_id for row in rows})
    return [
        row
        for row in rows
        if (account := accounts.get(row.user_id)) is not None
        and account.is_active
        and account.role == "instructor"
    ]


# --- Visitors ---------------------------------------------------------------------------
def _card(row: InstructorProfile, storage: ObjectStorage, settings: Settings) -> InstructorCardOut:
    """The short form, from the published copy only."""
    text = ProfileText.model_validate(row.published)
    photo = row.published_photo_id
    return InstructorCardOut(
        slug=row.slug,
        name_en=text.name_en,
        name_ar=text.name_ar,
        headline_en=text.headline_en,
        headline_ar=text.headline_ar,
        photo_url=media.image_url(storage, settings, photos.clean_key(row, photo)) if photo else "",
    )


async def list_public(
    session: AsyncSession, storage: ObjectStorage, settings: Settings
) -> list[InstructorCardOut]:
    """Everybody with a published profile."""
    return [_card(row, storage, settings) for row in await _shown(session)]


async def of_group(
    session: AsyncSession, storage: ObjectStorage, settings: Settings, slug: str
) -> list[InstructorCardOut]:
    """Who teaches a listed group, in the order they were assigned.

    Raises:
        NotFoundError: No such group, or it isn't public.
    """
    cohort = await cohorts.get_listed_cohort_by_slug(session, slug)
    course = (await get_courses(session, {cohort.course_id})).get(cohort.course_id)
    if course is None or course.status != "published":
        raise NotFoundError("Cohort not found.")
    order = await cohorts.instructors_of(session, cohort.id)
    rows = {row.user_id: row for row in await _shown(session, user_ids=order)}
    return [_card(rows[user_id], storage, settings) for user_id in order if user_id in rows]


async def get_public(
    session: AsyncSession, storage: ObjectStorage, settings: Settings, slug: str
) -> InstructorOut:
    """One instructor's page with the groups they teach now.

    Raises:
        NotFoundError: Unknown, not published, or taken down.
    """
    rows = await _shown(session, slug=slug)
    if not rows:
        raise NotFoundError("Instructor not found.")
    [row] = rows
    text = ProfileText.model_validate(row.published)
    groups = await cohorts.list_listed_by_id(
        session, set(await cohorts.taught_cohort_ids(session, row.user_id))
    )
    courses = await get_courses(session, {g.course_id for g in groups})
    return InstructorOut(
        **_card(row, storage, settings).model_dump(),
        bio_en=text.bio_en,
        bio_ar=text.bio_ar,
        links=text.links,
        groups=[
            TaughtOut(
                slug=g.slug,
                course_title_en=course.title_en,
                course_title_ar=course.title_ar,
                name_en=g.name_en,
                name_ar=g.name_ar,
                starts_on=g.starts_on,
            )
            for g in groups
            if (course := courses.get(g.course_id)) is not None and course.status == "published"
        ],
    )


# --- The instructor ---------------------------------------------------------------------
def mine(row: InstructorProfile, storage: ObjectStorage, settings: Settings) -> MyProfileOut:
    """The instructor's view of their profile."""
    ready = row.photo_id if row.photo_status == "ready" else None
    return MyProfileOut(
        text=ProfileText.model_validate(row.draft),
        slug=row.slug,
        waiting=row.waiting,
        published=row.published is not None,
        photo_status=row.photo_status,
        photo_url=media.image_url(storage, settings, photos.clean_key(row, ready)) if ready else "",
    )


def _slug(name: str) -> str:
    """A readable address that nobody has: "Mona Adel" becomes "mona-adel-4f2a"."""
    words = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-")
    return f"{words or 'instructor'}-{secrets.token_hex(2)}"


async def write(session: AsyncSession, user_id: UUID, text: ProfileText) -> InstructorProfile:
    """Save the text. It waits for an admin; visitors keep the version they see."""
    draft = text.model_dump(mode="json")
    row = await own(session, user_id, lock=True)
    if row is None:
        row = InstructorProfile(
            tenant_id=current_tenant(),
            user_id=user_id,
            slug=_slug(text.name_en),
            draft=draft,
            photo_status="none",
            waiting=True,
        )
        session.add(row)
    elif row.draft != draft:
        row.draft, row.waiting = draft, True
    await session.flush()
    return row


async def take_down(session: AsyncSession, row: InstructorProfile) -> bool:
    """Hide the profile from visitors at once; False if it wasn't shown.

    The instructor keeps the text and can send it in again.
    """
    was_shown, old = row.published is not None, row.published_photo_id
    row.published = row.published_at = row.published_photo_id = None
    row.waiting = False
    if old and old != row.photo_id:
        await photos.delete_files(session, photos.folder(row, old))
    await session.flush()
    return was_shown


# --- Admins -----------------------------------------------------------------------------
async def count_waiting(session: AsyncSession) -> int:
    """How many profiles an admin still has to read."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(InstructorProfile)
            .where(InstructorProfile.tenant_id == current_tenant(), InstructorProfile.waiting)
        )
        or 0
    )


async def list_for_admin(
    session: AsyncSession, storage: ObjectStorage, settings: Settings
) -> list[AdminProfileOut]:
    """Every profile, those that wait first."""
    rows = list(
        await session.scalars(
            select(InstructorProfile)
            .where(InstructorProfile.tenant_id == current_tenant())
            .order_by(InstructorProfile.waiting.desc(), InstructorProfile.id)
        )
    )
    accounts = await managed.get_accounts(session, {row.user_id for row in rows})
    return [
        AdminProfileOut(
            **mine(row, storage, settings).model_dump(),
            id=row.id,
            user_id=row.user_id,
            account_name=accounts[row.user_id].full_name if row.user_id in accounts else "",
            version=row.updated_at,
            shown=ProfileText.model_validate(row.published) if row.published else None,
        )
        for row in rows
    ]


async def get_locked(session: AsyncSession, profile_id: UUID) -> InstructorProfile:
    """One profile for an admin's decision.

    Raises:
        NotFoundError: No such profile.
    """
    row = await session.scalar(
        select(InstructorProfile)
        .where(InstructorProfile.tenant_id == current_tenant(), InstructorProfile.id == profile_id)
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("Profile not found.")
    return row


async def publish(session: AsyncSession, row: InstructorProfile, seen: datetime) -> None:
    """Show exactly the version the admin read, with its photo.

    Raises:
        ConflictError: ``profile_changed``: the instructor changed it meanwhile;
            ``photo_checking``: the photo isn't checked yet.
    """
    if row.updated_at != seen:
        raise ConflictError("The profile changed. Read it again.", reason="profile_changed")
    if row.photo_status == "processing":
        raise ConflictError("The photo is still being checked.", reason="photo_checking")
    old = row.published_photo_id
    row.published, row.published_at = dict(row.draft), datetime.now(UTC)
    row.published_photo_id = row.photo_id if row.photo_status == "ready" else None
    row.waiting = False
    if old and old != row.published_photo_id:
        await photos.delete_files(session, photos.folder(row, old))
    await session.flush()
